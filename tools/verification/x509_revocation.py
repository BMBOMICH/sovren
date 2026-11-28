"""Bounded X.509 revocation and platform trust-store helpers.

The library accepts only DER/PEM objects supplied by the caller.  Network
retrieval is opt-in, has a hard deadline and a response-size cap, and never
turns an unavailable responder into a successful validation result.
"""

from __future__ import annotations

import os
import platform
import re
import ssl
import subprocess
import sys
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable, Optional

from cryptography import x509
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec, ed25519, ed448, padding, rsa
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.serialization import Encoding


MAX_CERT_BYTES = 1 << 20
MAX_BUNDLE_BYTES = 16 << 20
MAX_CERTS = 4096
DEFAULT_TIMEOUT = 2.0
_PEM_CERT = re.compile(
    rb"-----BEGIN CERTIFICATE-----\s+.*?-----END CERTIFICATE-----",
    re.DOTALL,
)


@dataclass(frozen=True)
class RevocationResult:
    status: str  # good, revoked, unknown, invalid
    source: str
    reason: str
    checked_at: str


@dataclass(frozen=True)
class TrustStoreSnapshot:
    platform: str
    source: str
    certificates: tuple[bytes, ...]
    errors: tuple[str, ...]


def _now(at: Optional[datetime]) -> datetime:
    value = at or datetime.now(timezone.utc)
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _utc(value: Optional[datetime]) -> Optional[datetime]:
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _result(status: str, source: str, reason: str, at: Optional[datetime]) -> RevocationResult:
    return RevocationResult(status, source, reason, _now(at).isoformat())


def _cert(data: bytes) -> x509.Certificate:
    if len(data) > MAX_CERT_BYTES:
        raise ValueError("certificate exceeds bounded input")
    try:
        return x509.load_der_x509_certificate(data)
    except ValueError:
        return x509.load_pem_x509_certificate(data)


def _verify_signature(public_key, signature: bytes, payload: bytes, algorithm) -> None:
    if isinstance(public_key, rsa.RSAPublicKey):
        if algorithm is None:
            raise ValueError("RSA signature has no hash")
        public_key.verify(signature, payload, padding.PKCS1v15(), algorithm)
    elif isinstance(public_key, ec.EllipticCurvePublicKey):
        if algorithm is None:
            raise ValueError("ECDSA signature has no hash")
        public_key.verify(signature, payload, ec.ECDSA(algorithm))
    elif isinstance(public_key, (ed25519.Ed25519PublicKey, ed448.Ed448PublicKey)):
        public_key.verify(signature, payload)
    else:
        raise ValueError("unsupported revocation signer")


def _spki_subject_public_key(cert: x509.Certificate) -> bytes:
    """Return the subjectPublicKey BIT STRING payload from DER SubjectPublicKeyInfo."""
    data = cert.public_key().public_bytes(Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
    def tlv(offset: int):
        tag = data[offset]
        length = data[offset + 1]
        at = offset + 2
        if length & 0x80:
            n = length & 0x7f
            length = int.from_bytes(data[at:at + n], "big")
            at += n
        return tag, at, at + length
    tag, at, end = tlv(0)
    if tag != 0x30 or end != len(data):
        raise ValueError("malformed SubjectPublicKeyInfo")
    _, _, at = tlv(at)  # algorithm identifier
    tag, content, end = tlv(at)
    if tag != 0x03 or content >= end:
        raise ValueError("malformed subjectPublicKey")
    if data[content] != 0:
        raise ValueError("non-zero BIT STRING padding")
    return data[content + 1:end]


def check_crl(
    certificate: bytes | x509.Certificate,
    issuer: bytes | x509.Certificate,
    crl: bytes,
    *,
    at: Optional[datetime] = None,
) -> RevocationResult:
    """Check one CRL, including issuer, signature and validity windows."""

    checked = _now(at)
    try:
        cert = certificate if isinstance(certificate, x509.Certificate) else _cert(certificate)
        issuer_cert = issuer if isinstance(issuer, x509.Certificate) else _cert(issuer)
        if cert.issuer != issuer_cert.subject:
            return _result("invalid", "crl", "certificate issuer does not match supplied issuer", checked)
        if len(crl) > MAX_CERT_BYTES:
            return _result("invalid", "crl", "CRL exceeds bounded input", checked)
        try:
            parsed = x509.load_der_x509_crl(crl)
        except ValueError:
            parsed = x509.load_pem_x509_crl(crl)
        if parsed.issuer != issuer_cert.subject:
            return _result("invalid", "crl", "CRL issuer does not match certificate issuer", checked)
        try:
            key_usage = issuer_cert.extensions.get_extension_for_class(x509.KeyUsage).value
        except x509.ExtensionNotFound:
            pass
        else:
            if not key_usage.crl_sign:
                return _result("invalid", "crl", "issuer key usage does not permit CRL signing", checked)
        if not parsed.is_signature_valid(issuer_cert.public_key()):
            return _result("invalid", "crl", "CRL signature verification failed", checked)
        if (_utc(getattr(parsed, "last_update_utc", None)) or _utc(parsed.last_update)) > checked:
            return _result("unknown", "crl", "CRL is not yet valid", checked)
        next_update = _utc(getattr(parsed, "next_update_utc", None)) or _utc(parsed.next_update)
        if next_update is None or next_update < checked:
            return _result("unknown", "crl", "CRL is stale or has no nextUpdate", checked)
        entry = parsed.get_revoked_certificate_by_serial_number(cert.serial_number)
        if entry is not None:
            return _result("revoked", "crl", "serial is present in CRL", checked)
        return _result("good", "crl", "serial is absent from a current CRL", checked)
    except Exception as exc:  # malformed/unverifiable inputs fail closed
        return _result("invalid", "crl", type(exc).__name__, checked)


def check_ocsp(
    certificate: bytes | x509.Certificate,
    issuer: bytes | x509.Certificate,
    response: bytes,
    *,
    at: Optional[datetime] = None,
) -> RevocationResult:
    """Check a single-response OCSP reply and bind it to cert and issuer."""

    checked = _now(at)
    try:
        cert = certificate if isinstance(certificate, x509.Certificate) else _cert(certificate)
        issuer_cert = issuer if isinstance(issuer, x509.Certificate) else _cert(issuer)
        if cert.issuer != issuer_cert.subject:
            return _result("invalid", "ocsp", "certificate issuer does not match supplied issuer", checked)
        if len(response) > MAX_CERT_BYTES:
            return _result("invalid", "ocsp", "OCSP response exceeds bounded input", checked)
        parsed = x509.ocsp.load_der_ocsp_response(response)
        if parsed.response_status is not x509.ocsp.OCSPResponseStatus.SUCCESSFUL:
            return _result("unknown", "ocsp", "responder returned no usable response", checked)
        if parsed.responder_name is not None:
            if parsed.responder_name != issuer_cert.subject:
                return _result("invalid", "ocsp", "responder name does not match issuer", checked)
        elif parsed.responder_key_hash is not None:
            responder_key = hashes.Hash(hashes.SHA1())
            responder_key.update(_spki_subject_public_key(issuer_cert))
            if responder_key.finalize() != parsed.responder_key_hash:
                return _result("invalid", "ocsp", "responder key hash does not match issuer", checked)
        else:
            return _result("invalid", "ocsp", "response has no responder identity", checked)
        if parsed.serial_number != cert.serial_number:
            return _result("invalid", "ocsp", "serial does not match certificate", checked)
        expected_name = hashes.Hash(parsed.hash_algorithm)
        expected_name.update(issuer_cert.subject.public_bytes())
        if expected_name.finalize() != parsed.issuer_name_hash:
            return _result("invalid", "ocsp", "issuer name hash mismatch", checked)
        expected_key = hashes.Hash(parsed.hash_algorithm)
        # RFC 6960 hashes the subjectPublicKey BIT STRING, not the SPKI wrapper.
        expected_key.update(_spki_subject_public_key(issuer_cert))
        if expected_key.finalize() != parsed.issuer_key_hash:
            return _result("invalid", "ocsp", "issuer key hash mismatch", checked)
        this_update = _utc(getattr(parsed, "this_update_utc", None)) or _utc(parsed.this_update)
        next_update = _utc(getattr(parsed, "next_update_utc", None)) or _utc(parsed.next_update)
        if this_update > checked or next_update is None or next_update < checked:
            return _result("unknown", "ocsp", "OCSP response is outside its validity window", checked)
        _verify_signature(issuer_cert.public_key(), parsed.signature, parsed.tbs_response_bytes, parsed.signature_hash_algorithm)
        if parsed.certificate_status is x509.ocsp.OCSPCertStatus.REVOKED:
            return _result("revoked", "ocsp", "responder reports revoked", checked)
        if parsed.certificate_status is x509.ocsp.OCSPCertStatus.GOOD:
            return _result("good", "ocsp", "responder reports good", checked)
        return _result("unknown", "ocsp", "responder reports unknown", checked)
    except Exception as exc:
        return _result("invalid", "ocsp", f"{type(exc).__name__}: {exc}", checked)


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def fetch_ocsp(url: str, request_der: bytes, *, timeout: float = DEFAULT_TIMEOUT, max_bytes: int = MAX_CERT_BYTES) -> bytes:
    """Fetch an OCSP request with strict URL, time and response-size bounds."""

    if not (0.05 <= timeout <= 30.0):
        raise ValueError("timeout outside bounded range")
    if len(url) > 2048 or not (url.startswith("http://") or url.startswith("https://")):
        raise ValueError("OCSP URL must be bounded HTTP(S)")
    if len(request_der) > 64 * 1024 or max_bytes < 1 or max_bytes > MAX_BUNDLE_BYTES:
        raise ValueError("OCSP request/response exceeds bound")
    req = urllib.request.Request(url, data=request_der, method="POST", headers={"Content-Type": "application/ocsp-request", "Accept": "application/ocsp-response"})
    opener = urllib.request.build_opener(_NoRedirect)
    deadline = time.monotonic() + timeout
    try:
        with opener.open(req, timeout=timeout) as reply:
            if getattr(reply, "status", 200) != 200:
                raise ValueError("OCSP responder returned HTTP status %s" % getattr(reply, "status", "unknown"))
            # Read one bounded chunk at a time, resetting the socket timeout to
            # the remaining total budget. read1() avoids waiting for a full
            # chunk when a peer drips bytes slowly.
            raw = getattr(getattr(reply, "fp", None), "raw", None)
            sock = getattr(raw, "_sock", None)
            read_chunk = getattr(reply, "read1", reply.read)
            body = bytearray()
            while True:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise TimeoutError("OCSP retrieval exceeded total deadline")
                if sock is not None:
                    sock.settimeout(remaining)
                chunk = read_chunk(min(64 * 1024, max_bytes + 1 - len(body)))
                if not chunk:
                    break
                body.extend(chunk)
                if len(body) > max_bytes:
                    raise ValueError("OCSP response exceeds bound")
            if time.monotonic() > deadline:
                raise TimeoutError("OCSP retrieval exceeded total deadline")
            return bytes(body)
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise TimeoutError("bounded OCSP retrieval failed") from exc


def check_revocation(
    certificate: bytes | x509.Certificate,
    issuer: bytes | x509.Certificate,
    *,
    ocsp_response: Optional[bytes] = None,
    crl: Optional[bytes] = None,
    at: Optional[datetime] = None,
    hard_fail: bool = True,
) -> RevocationResult:
    """Prefer OCSP, then CRL; unknown is never accepted in hard-fail mode."""

    ocsp_result = check_ocsp(certificate, issuer, ocsp_response, at=at) if ocsp_response is not None else None
    if ocsp_result is not None and ocsp_result.status in {"good", "revoked", "invalid"}:
        return ocsp_result
    crl_result = check_crl(certificate, issuer, crl, at=at) if crl is not None else None
    if crl_result is not None and crl_result.status in {"good", "revoked", "invalid"}:
        return crl_result
    result = crl_result or ocsp_result or _result("unknown", "none", "no revocation evidence", at)
    if hard_fail:
        return result
    return _result("unknown", result.source, result.reason, at)


def _parse_certificates(blob: bytes) -> list[bytes]:
    if len(blob) > MAX_BUNDLE_BYTES:
        raise ValueError("trust store exceeds bounded input")
    out: list[bytes] = []
    for match in _PEM_CERT.finditer(blob):
        if len(out) >= MAX_CERTS:
            break
        try:
            out.append(x509.load_pem_x509_certificate(match.group()).public_bytes(Encoding.DER))
        except ValueError:
            continue
    if not out and blob:
        try:
            out.append(x509.load_der_x509_certificate(blob).public_bytes(Encoding.DER))
        except ValueError:
            pass
    return out


def discover_trust_store(*, timeout: float = DEFAULT_TIMEOUT) -> TrustStoreSnapshot:
    """Discover system roots on Linux, macOS and Windows without fallback trust."""

    if not (0.05 <= timeout <= 30.0):
        raise ValueError("timeout outside bounded range")
    system = platform.system()
    certs: list[bytes] = []
    errors: list[str] = []
    source = "none"
    if system == "Windows":
        source = "windows-cryptoapi-root"
        try:
            for der, encoding, trust in ssl.enum_certificates("ROOT"):
                if len(certs) >= MAX_CERTS:
                    break
                if encoding == "x509_asn" and isinstance(der, bytes) and len(der) <= MAX_CERT_BYTES:
                    certs.append(der)
        except (AttributeError, OSError) as exc:
            errors.append(type(exc).__name__)
    elif system == "Darwin":
        source = "macos-keychain"
        try:
            proc = subprocess.run(
                ["security", "find-certificate", "-a", "-p", "/System/Library/Keychains/SystemRootCertificates.keychain"],
                capture_output=True, check=False, timeout=timeout,
            )
            if proc.returncode == 0:
                certs.extend(_parse_certificates(proc.stdout))
            else:
                errors.append("security exit %d" % proc.returncode)
        except (OSError, subprocess.TimeoutExpired) as exc:
            errors.append(type(exc).__name__)
    else:
        source = "linux-system-certificates"
        candidates: list[Path] = []
        env_file = os.environ.get("SSL_CERT_FILE")
        if env_file:
            candidates.append(Path(env_file))
        candidates += [Path("/etc/ssl/certs/ca-certificates.crt"), Path("/etc/pki/tls/certs/ca-bundle.crt")]
        for path in candidates:
            try:
                if path.is_file() and path.stat().st_size <= MAX_BUNDLE_BYTES:
                    certs.extend(_parse_certificates(path.read_bytes()))
                    if certs:
                        break
            except OSError as exc:
                errors.append(type(exc).__name__)
        if not certs:
            for directory in (Path("/etc/ssl/certs"), Path("/etc/pki/tls/certs")):
                try:
                    for path in sorted(directory.iterdir(), key=lambda p: p.name)[:MAX_CERTS]:
                        if path.is_file() and path.stat().st_size <= MAX_CERT_BYTES:
                            certs.extend(_parse_certificates(path.read_bytes()))
                            if len(certs) >= MAX_CERTS:
                                break
                    if certs:
                        break
                except OSError as exc:
                    errors.append(type(exc).__name__)
    # ssl's configured paths are a bounded, read-only final discovery source.
    if not certs:
        try:
            context = ssl.create_default_context()
            certs = [x for x in context.get_ca_certs(binary_form=True) if len(x) <= MAX_CERT_BYTES][:MAX_CERTS]
            if certs:
                source += ":ssl-default"
        except Exception as exc:
            errors.append(type(exc).__name__)
    # Deduplicate by DER bytes while preserving deterministic order.
    unique = tuple(dict.fromkeys(certs[:MAX_CERTS]))
    return TrustStoreSnapshot(system, source, unique, tuple(errors))


__all__ = ["RevocationResult", "TrustStoreSnapshot", "check_crl", "check_ocsp", "check_revocation", "discover_trust_store", "fetch_ocsp"]
