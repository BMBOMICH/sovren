#!/usr/bin/env python3
"""C2: CRL/OCSP revocation and platform trust-store discovery gate."""

from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import NamedTemporaryFile
import sys
import threading
import time
from types import SimpleNamespace
from unittest.mock import patch

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509 import ocsp

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "verification"))
import x509_revocation as revocation  # noqa: E402
from x509_revocation import check_crl, check_ocsp, check_revocation, discover_trust_store, fetch_ocsp  # noqa: E402


def certificate(subject, issuer, key, signer, serial, ca=False):
    now = datetime.now(timezone.utc)
    return (
        x509.CertificateBuilder()
        .subject_name(x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, subject)]))
        .issuer_name(x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, issuer)]))
        .public_key(key.public_key())
        .serial_number(serial)
        .not_valid_before(now - timedelta(minutes=1))
        .not_valid_after(now + timedelta(days=1))
        .add_extension(x509.BasicConstraints(ca=ca, path_length=None), critical=True)
        .sign(signer, hashes.SHA256())
    )


def main():
    root_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    leaf_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    root = certificate("C2 root", "C2 root", root_key, root_key, 1, True)
    leaf = certificate("C2 leaf", "C2 root", leaf_key, root_key, 7)
    misissued = certificate("C2 misissued", "C2 other", leaf_key, root_key, 8)
    now = datetime.now(timezone.utc)
    revoked = (
        x509.RevokedCertificateBuilder()
        .serial_number(leaf.serial_number)
        .revocation_date(now - timedelta(minutes=1))
        .build()
    )
    crl = (
        x509.CertificateRevocationListBuilder()
        .issuer_name(root.subject)
        .last_update(now - timedelta(minutes=1))
        .next_update(now + timedelta(hours=1))
        .add_revoked_certificate(revoked)
        .sign(root_key, hashes.SHA256())
    )
    good_crl = (
        x509.CertificateRevocationListBuilder()
        .issuer_name(root.subject)
        .last_update(now - timedelta(minutes=1))
        .next_update(now + timedelta(hours=1))
        .sign(root_key, hashes.SHA256())
    )
    def response(status):
        revocation_time = now - timedelta(minutes=1) if status is ocsp.OCSPCertStatus.REVOKED else None
        builder = ocsp.OCSPResponseBuilder().add_response(
            cert=leaf, issuer=root, algorithm=hashes.SHA256(),
            cert_status=status, this_update=now - timedelta(minutes=1),
            next_update=now + timedelta(hours=1), revocation_time=revocation_time,
            revocation_reason=x509.ReasonFlags.key_compromise if revocation_time else None,
        )
        return builder.responder_id(ocsp.OCSPResponderEncoding.NAME, root).sign(root_key, hashes.SHA256()).public_bytes(serialization.Encoding.DER)

    checks = [
        (check_crl(leaf, root, crl.public_bytes(serialization.Encoding.DER)), "revoked"),
        (check_crl(leaf, root, good_crl.public_bytes(serialization.Encoding.DER)), "good"),
        (check_ocsp(leaf, root, response(ocsp.OCSPCertStatus.REVOKED)), "revoked"),
        (check_ocsp(leaf, root, response(ocsp.OCSPCertStatus.GOOD)), "good"),
        (check_revocation(leaf, root, crl=crl.public_bytes(serialization.Encoding.DER)), "revoked"),
        (check_revocation(leaf, root), "unknown"),
    ]
    assert all(got.status == want for got, want in checks), [(got.status, got.reason, want) for got, want in checks]
    assert check_crl(misissued, root, good_crl.public_bytes(serialization.Encoding.DER)).status == "invalid"
    assert check_ocsp(misissued, root, response(ocsp.OCSPCertStatus.GOOD)).status == "invalid"
    unknown_ocsp = response(ocsp.OCSPCertStatus.UNKNOWN)
    assert check_revocation(leaf, root, ocsp_response=unknown_ocsp, crl=good_crl.public_bytes(serialization.Encoding.DER)).status == "good"
    assert check_revocation(leaf, root, ocsp_response=unknown_ocsp).status == "unknown"
    malformed = check_crl(leaf, root, b"bad").status
    assert malformed == "invalid", malformed
    snapshot = discover_trust_store(timeout=2.0)
    assert snapshot.certificates, (snapshot.platform, snapshot.source, snapshot.errors)

    # Exercise each platform adapter without relying on the runner's OS.
    root_der = root.public_bytes(serialization.Encoding.DER)
    root_pem = root.public_bytes(serialization.Encoding.PEM)
    with patch.object(revocation.platform, "system", return_value="Windows"), patch.object(
        revocation.ssl, "enum_certificates", return_value=[(root_der, "x509_asn", None)], create=True
    ):
        windows = discover_trust_store(timeout=1.0)
    assert windows.source == "windows-cryptoapi-root" and windows.certificates == (root_der,), windows
    with patch.object(revocation.platform, "system", return_value="Darwin"), patch.object(
        revocation.subprocess, "run", return_value=SimpleNamespace(returncode=0, stdout=root_pem)
    ) as security_run:
        macos = discover_trust_store(timeout=1.0)
    assert macos.source == "macos-keychain" and macos.certificates == (root_der,), macos
    assert security_run.call_args.kwargs["timeout"] == 1.0
    with NamedTemporaryFile() as bundle, patch.object(revocation.platform, "system", return_value="Linux"), patch.dict(
        revocation.os.environ, {"SSL_CERT_FILE": bundle.name}
    ):
        bundle.write(root_pem)
        bundle.flush()
        linux = discover_trust_store(timeout=1.0)
    assert linux.source == "linux-system-certificates" and linux.certificates == (root_der,), linux

    class SlowResponseHandler(BaseHTTPRequestHandler):
        def do_POST(self):
            self.rfile.read(int(self.headers.get("Content-Length", "0")))
            self.send_response(200)
            self.send_header("Content-Length", "10")
            self.end_headers()
            for _ in range(10):
                try:
                    self.wfile.write(b"x")
                    self.wfile.flush()
                except (BrokenPipeError, ConnectionResetError):
                    return
                time.sleep(0.06)

        def log_message(self, *_args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), SlowResponseHandler)
    server_thread = threading.Thread(target=server.serve_forever, daemon=True)
    server_thread.start()
    started = time.monotonic()
    try:
        try:
            fetch_ocsp("http://127.0.0.1:%d/ocsp" % server.server_port, b"x", timeout=0.2, max_bytes=100)
        except TimeoutError:
            pass
        else:
            raise AssertionError("slow-drip OCSP response exceeded total timeout but was accepted")
    finally:
        server.shutdown()
        server.server_close()
        server_thread.join(timeout=1.0)
    assert time.monotonic() - started < 1.0, "OCSP total timeout was not enforced"
    for bad in (0.0, 31.0):
        try:
            fetch_ocsp("http://127.0.0.1/ocsp", b"x", timeout=bad)
        except ValueError:
            pass
        else:
            raise AssertionError("unbounded timeout accepted")
    print("C2: CRL/OCSP issuer and responder binding, freshness, fallback, total timeout, hard-fail behavior, and Linux/macOS/Windows trust-store discovery passed")


if __name__ == "__main__":
    main()
