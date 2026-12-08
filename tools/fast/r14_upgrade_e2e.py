#!/usr/bin/env python3
"""Exercise `bin/sov.py upgrade` against a locally served pinned release ZIP."""
import argparse
import datetime
import hashlib
import http.server
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tempfile
import threading
import ssl

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from package_release import package

FIXTURE = ROOT / "tools/fast/fixtures/rollout_hello.sov"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def run(args, env, expected=0):
    result = subprocess.run([str(x) for x in args], cwd=ROOT, env=env,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            timeout=120)
    if result.returncode != expected:
        raise AssertionError({"args": [str(x) for x in args],
                              "returncode": result.returncode,
                              "stdout": result.stdout.decode("utf-8", "replace"),
                              "stderr": result.stderr.decode("utf-8", "replace")})
    return result


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--output", type=Path, required=True)
    args = ap.parse_args()

    with tempfile.TemporaryDirectory(prefix="sovren-r14b-") as temp:
        base = Path(temp)
        profile = "windows-x64" if os.name == "nt" else "linux-x64"
        archive = base / ("sovren-" + profile + "-local.zip")
        package_report = package(archive)
        payload = archive.read_bytes()
        manifest = {
            "schema": 1,
            "algorithm": "sha256",
            "artifact": archive.name,
            "bytes": len(payload),
            "sha256": sha(payload),
            "profiles": package_report["profiles"],
            "pinned_files": package_report["pinned_files"],
            "published": False,
        }
        manifest_path = base / "SHA256SUMS.json"
        manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        assert json.loads(manifest_path.read_text(encoding="utf-8"))["sha256"] == sha(payload)

        cert, key = base / "localhost-cert.pem", base / "localhost-key.pem"
        openssl = shutil.which("openssl")
        if openssl is None and os.name == "nt":
            candidate = Path(os.environ.get("ProgramFiles", "C:/Program Files")) / "Git/usr/bin/openssl.exe"
            if candidate.is_file():
                openssl = str(candidate)
        if openssl is None:
            raise RuntimeError("OpenSSL is required to issue the ephemeral loopback certificate")
        subprocess.run([
            openssl, "req", "-x509", "-newkey", "rsa:2048", "-nodes",
            "-keyout", str(key), "-out", str(cert), "-days", "1",
            "-subj", "/CN=localhost",
            "-addext", "subjectAltName=DNS:localhost,IP:127.0.0.1",
        ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=30)

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                if self.path != "/" + archive.name:
                    self.send_error(404)
                    return
                self.send_response(200)
                self.send_header("Content-Type", "application/zip")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            def log_message(self, *unused):
                pass

        server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(cert, key)
        server.socket = context.wrap_socket(server.socket, server_side=True)
        thread = threading.Thread(target=server.serve_forever,
                                  kwargs={"poll_interval": 0.02}, daemon=True)
        thread.start()

        env = dict(os.environ, SSL_CERT_FILE=str(cert), PYTHONDONTWRITEBYTECODE="1")
        env.pop("SOVREN_NO_UPDATE", None)
        url = f"https://127.0.0.1:{server.server_port}/{archive.name}"
        cli = [sys.executable, ROOT / "bin/sov.py", "upgrade", "--url", url,
               "--sha256", manifest["sha256"]]
        runs = []
        try:
            for number in range(1, 4):
                prefix = base / f"install-{number}"
                check = run([*cli, "--prefix", prefix, "--check"], env)
                assert ("Verified distribution: " + profile).encode() in check.stdout
                assert not prefix.exists(), "--check modified the installation prefix"
                upgrade = run([*cli, "--prefix", prefix], env)
                assert ("Upgraded " + profile).encode() in upgrade.stdout
                def installed(name, *arguments):
                    launcher = prefix / "bin" / (name + (".cmd" if os.name == "nt" else ""))
                    if os.name == "nt":
                        return run([os.environ.get("COMSPEC", "cmd.exe"), "/d", "/c", launcher, *arguments], env)
                    return run([launcher, *arguments], env)
                version = installed("sov", "version")
                hello = installed("sov", "run", FIXTURE)
                alias = installed("sovren", "run", FIXTURE)
                assert hello.stdout == alias.stdout == b"42\n"
                assert hello.returncode == alias.returncode == 0
                runs.append({
                    "run_id": f"R14b-{number}",
                    "check": "passed",
                    "upgrade": "passed",
                    "installed_version_stdout": version.stdout.decode().strip(),
                    "sov_alias_output": hello.stdout.decode().strip(),
                    "sovren_alias_output": alias.stdout.decode().strip(),
                    "install_prefix_isolated": True,
                })
        finally:
            server.shutdown()
            server.server_close()
            thread.join(2)

        assert len(runs) == 3
        report = {
            "schema": 1,
            "task": "R14b local bundle upgrade end-to-end verification",
            "measured_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "source_head": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
            "source_dirty": bool(subprocess.check_output(["git", "status", "--porcelain"], cwd=ROOT)),
            "profile": profile,
            "host": {"platform": platform.platform(), "machine": platform.machine(),
                     "python": sys.version.split()[0]},
            "endpoint": "ephemeral loopback HTTPS; generated self-signed certificate trusted only by this test process",
            "archive_format": "ZIP (the current upgrade implementation's supported release package format)",
            "archive_sha256_manifest": manifest,
            "manifest_sha256": sha(manifest_path.read_bytes()),
            "runs": runs,
            "passed": True,
            "public_github_release_used": False,
            "git_tag_created": False,
        }
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
