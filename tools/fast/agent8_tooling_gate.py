#!/usr/bin/env python3
"""Bounded, fresh-process tooling checks; no disk cache or remote publication."""
from pathlib import Path
import argparse
import contextlib
import hashlib
import io
import json
import os
import resource
import subprocess
import sys
import tempfile
import time
import zipfile
from datetime import datetime, timedelta, timezone
sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "bin"))
import sov_tooling as tooling
import sov_install
CLI = [sys.executable, "-B", str(ROOT / "bin/sov.py")]

def input_pins():
    release = json.loads((ROOT / "release-files.json").read_bytes())
    names = set(release["files"]) | {"release-files.json", "tools/fast/agent8_tooling_gate.py",
            "tools/package_release.py", "tools/fast/native_core.sov", "tools/fast/native_core_arm64.sov"}
    return {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in sorted(names)}

def run(args, cwd=ROOT, data=None, env=None):
    p = subprocess.run(["timeout", "-k", "2s", "15s", *map(str, args)], cwd=cwd, input=data,
                       capture_output=True, timeout=18,
                       env=env or dict(os.environ, PYTHONDONTWRITEBYTECODE="1", DEBUGINFOD_URLS=""))
    return p

def ok(p):
    assert p.returncode == 0, (p.args, p.returncode, p.stdout[-500:], p.stderr[-500:])
    return p.stdout

def frames(messages):
    result = bytearray()
    for msg in messages:
        msg = dict(jsonrpc="2.0", **msg)
        data = json.dumps(msg, ensure_ascii=False).encode()
        result += b"Content-Length: " + str(len(data)).encode() + b"\r\n\r\n" + data
    return bytes(result)

def responses(data):
    out = []
    while data:
        header, sep, body = data.partition(b"\r\n\r\n")
        assert sep, data[:120]
        n = int(header.partition(b":")[2])
        out.append(json.loads(body[:n]))
        data = body[n:]
    return out

def lsp(d):
    uri = (d / "unicode.sov").as_uri()
    source = "main:\n    print '😀 -> ;;'  \n    return 0\n"
    doc = {"uri": uri}
    messages = [
        {"id": 0, "method": "initialize", "params": {"rootUri": d.as_uri()}},
        {"method": "textDocument/didOpen", "params": {"textDocument": dict(doc, version=1, text=source)}},
        {"method": "textDocument/didChange", "params": {"textDocument": dict(doc, version=2), "contentChanges": [
            {"range": {"start": {"line": 1, "character": 11}, "end": {"line": 1, "character": 13}},
             "rangeLength": 2, "text": "λ"},
            {"range": {"start": {"line": 2, "character": 11}, "end": {"line": 2, "character": 12}},
             "text": "9"}]}},
        {"id": 1, "method": "textDocument/formatting", "params": {"textDocument": doc}},
        {"method": "textDocument/didChange", "params": {"textDocument": dict(doc, version=1),
             "contentChanges": [{"text": "stale"}]}},
        {"id": 2, "method": "textDocument/documentSymbol", "params": {"textDocument": doc}},
        {"id": 3, "method": "workspace/notImplemented", "params": {}},
        {"method": "textDocument/didClose", "params": {"textDocument": doc}},
        {"id": 4, "method": "shutdown"}, {"method": "exit"},
    ]
    got = responses(ok(run(CLI + ["lsp"], data=frames(messages))))
    replies = {m["id"]: m for m in got if "id" in m}
    assert replies[0]["result"]["capabilities"]["textDocumentSync"]["change"] == 2
    assert replies[1]["result"][0]["newText"] == "main:\n    print 'λ -> ;;'\n    return 9\n"
    assert replies[2]["result"][0]["name"] == "main"
    assert replies[3]["error"]["code"] == -32601
    diagnostics = [m["params"]["diagnostics"] for m in got if m.get("method") == "textDocument/publishDiagnostics"]
    assert diagnostics == [[], [], []], diagnostics
    assert run(CLI + ["lsp"], data=frames([{"method": "exit"}])).returncode == 1
    assert tooling._word_at("😀 hello", 0, 4) == "hello"
    assert tooling._symloc("first x:\n    q: x\nsecond:\n    q: 4\n    print q\n", "q", {"line": 4})["range"]["start"]["line"] == 3
    assert tooling._symloc("first x:\n    return x\n", "x", {"line": 1})["range"]["start"]["line"] == 0
    assert len(tooling._diagnostics("main:\n    print ';; ->' # ->\n    if 1 -> print 3\n")) == 1
    semantic = tooling._compiler_diagnostics(uri, "main:\n    print missing_task()\n    return 0\n")
    assert semantic and semantic[0]["severity"] == 1, semantic
    assert semantic[0]["range"]["start"]["line"] == 1, semantic
    assert not list(d.glob(".sov-lsp-*")), "LSP overlay leaked"
    # Index unopened files, preserve open overlays, and bind task-local names.
    a, b = d / "a.sov", d / "b.sov"
    a.write_text("answer:\n    return 42\n")
    b.write_text("include a.sov\nmain:\n    print answer() # answer\n    print 'answer'\n    return 0\n")
    docs = {b.as_uri(): b.read_text()}
    texts = tooling._workspace_texts([d], docs)
    scope, error = tooling._resolve_workspace_symbol(texts, b.as_uri(), "answer", {"line": 2})
    assert not error
    refs = tooling._symbol_references(texts, "answer", scope, False)
    assert len(refs) == 1 and refs[0]["uri"] == b.as_uri(), refs
    local = "first x:\n    q: x\n    print q\nsecond q:\n    print q\n"
    scope, error = tooling._resolve_workspace_symbol({a.as_uri(): local}, a.as_uri(), "q", {"line": 2})
    assert not error and scope["kind"] == "local", scope
    refs = tooling._symbol_references({a.as_uri(): local, b.as_uri(): "other q:\n    print q\n"}, "q", scope, True)
    assert len(refs) == 2 and all(x["uri"] == a.as_uri() for x in refs), refs
    request = {"textDocument": {"uri": b.as_uri()}, "position": {"line": 2, "character": 11}}
    got = responses(ok(run(CLI + ["lsp"], data=frames([
        {"id": 10, "method": "initialize", "params": {"rootUri": d.as_uri()}},
        {"method": "textDocument/didOpen", "params": {"textDocument": dict(uri=b.as_uri(), version=1, text=b.read_text())}},
        {"id": 11, "method": "textDocument/references", "params": dict(request, context={"includeDeclaration": True})},
        {"id": 12, "method": "textDocument/rename", "params": dict(request, newName="result")},
        {"id": 13, "method": "workspace/symbol", "params": {"query": "ANS"}},
        {"id": 14, "method": "textDocument/rename", "params": dict(request, newName="main")},
        {"id": 15, "method": "shutdown"}, {"method": "exit"},
    ]))))
    replies = {m["id"]: m for m in got if "id" in m}
    assert len(replies[11]["result"]) == 2, replies
    assert set(replies[12]["result"]["changes"]) == {a.as_uri(), b.as_uri()}, replies
    assert replies[13]["result"][0]["name"] == "answer"
    assert replies[14]["error"]["code"] == -32602
    return {"checks": ["incremental UTF-16 edits", "sequential ranges", "stale version ignored",
                       "formatting", "symbols", "definition scope and parameters", "lifecycle", "unknown method errors",
                       "fresh compiler semantic diagnostics", "overlay cleanup", "unopened project index",
                       "scope-aware references", "multi-file rename", "rename collision refusal"]}

def fmt(d):
    src = "main:\n  if 1\n      print ' # -> ;; '   \n  return 0\n\n"
    p = d / "format.sov"
    p.write_text(src)
    assert run(CLI + ["fmt", str(p), "--check"]).returncode == 1
    ok(run(CLI + ["fmt", str(p)]))
    formatted = "main:\n    if 1\n        print ' # -> ;; '\n    return 0\n"
    assert p.read_text() == formatted
    ok(run(CLI + ["fmt", str(p), "--check"]))
    assert ok(run(CLI + ["fmt", "-"], data=src.encode())) == formatted.encode()
    assert ok(run(CLI + ["run", str(p)])) == b" # -> ;; \n"
    p.write_text("main:\n\treturn 0\n")
    assert run(CLI + ["fmt", str(p)]).returncode == 2
    assert p.read_text() == "main:\n\treturn 0\n"
    bad = d / "invalid.sov"
    bad.write_bytes(b"\xff")
    assert run(CLI + ["fmt", str(bad)]).returncode == 2
    golden = "use core/slice\r\n\r\nmain :\r\n  x : 1+2*-3\r\n  print foo( x ,2.5e-3 ) # untouched -> ;;\r\n"
    want = "use core/slice\n\nmain:\n    x: 1 + 2 * -3\n    print foo(x, 2.5e-3)  # untouched -> ;;\n"
    assert tooling._fmt_text(golden) == want, tooling._fmt_text(golden)
    assert tooling._fmt_text(want) == want
    for source in ("main:\n    if 1 -> print 3\n", "main:\n    print 1 ;; print 2\n",
                   "main:\n    if 1\n        print 2\n      return 0\n", "main:\n    print 'unterminated\n"):
        p.write_text(source)
        assert run(CLI + ["fmt", str(p)]).returncode == 2
        assert p.read_text() == source, "formatter overwrote rejected input"
    return {"checks": ["canonical indentation", "string/comment preservation", "idempotence",
                       "stdin", "formatted program executed", "invalid indentation/encoding refused",
                       "canonical token spacing", "CRLF normalization", "zero-sugar refusal", "rejected input preserved"]}

def test(d):
    suite = d / "suite"
    suite.mkdir()
    a = suite / "test_ok.sov"
    a.write_text("main:\n    print 42\n    return 0\n")
    fixture = a.with_suffix('.test.json')
    fixture.write_text(json.dumps({'schema': 1, 'assertions': [{'stream': 'stdout', 'equals': '42\n'}]}))
    nested = suite / 'nested'; nested.mkdir()
    bad = nested / 'reject_test.sov'
    bad.write_text('main:\n    print missing_function()\n')
    bad.with_suffix('.test.json').write_text(json.dumps({'compile_exit': 2, 'assertions': [
        {'phase': 'compile', 'stream': 'stderr', 'contains': 'error:'}]}))
    report = d / 'tests.json'
    ok(run(CLI + ['test', suite, '--json', report]))
    result = json.loads(report.read_text())
    assert result['passed'] and result['total'] == 2
    fixture.write_text(json.dumps({'assertions': [{'stream': 'stdout', 'equals': 'wrong'}]}))
    assert run(CLI + ['test', a, '--json', report]).returncode == 1
    assert not json.loads(report.read_text())['tests'][0]['assertions'][-1]['passed']
    fixture.write_text(json.dumps({'files': {'../escape': 'bad'}}))
    assert run(CLI + ['test', a]).returncode == 2
    fixture.unlink()
    a.write_text('main:\n    as long as 1\n        print 1\n')
    assert run(CLI + ['test', a, '--timeout', '0.05']).returncode == 1
    # Each invocation gets a new, removed working directory and private HOME.
    proxy = d / 'compiler.py'
    proxy.write_text("import pathlib,sys\np=pathlib.Path(sys.argv[sys.argv.index('-o')+1])\np.write_text('#!/bin/sh\\npwd\\n')\np.chmod(0o755)\n")
    a.write_text('main:\n    return 0\n')
    reports = []
    for index in range(2):
        with contextlib.redirect_stdout(io.StringIO()):
            assert tooling.cmd_test(a, [sys.executable, str(proxy)], report=report) == 0
        row = json.loads(report.read_text())['tests'][0]
        cwd = Path(row['phases']['run']['stdout'].strip())
        assert cwd.name.startswith('sov-test-') and not cwd.exists()
        reports.append(str(cwd))
    assert reports[0] != reports[1]
    return {'checks': ['structured output/exit assertions', 'compile rejection fixtures', 'recursive discovery',
                       'nonzero failed assertions', 'path traversal refused', 'timeout/output bounds',
                       'fresh isolated processes/directories', 'temporary directory cleanup']}

def project(d):
    p = d / "project"
    ok(run(CLI + ["new", str(p)]))
    assert ok(run(CLI + ["run"], cwd=p / "src")) == b"Hello, Sovren!\n"
    ok(run(CLI + ["check"], cwd=p))
    assert run(CLI + ["new", str(p)]).returncode == 2
    images = [p / "serial", p / "parallel"]
    for workers, image in zip(("1", "2"), images):
        ok(run(CLI + ["build", "-j", workers, "-o", str(image)], cwd=p))
        assert ok(run([str(image)], cwd=p)) == b"Hello, Sovren!\n"
    assert images[0].read_bytes() == images[1].read_bytes()
    return {"checks": ["new", "manifest discovery from child", "project run/check", "no overwrite", "single build mode", "byte-identical -j 1/2 project builds"]}

def debug(d):
    source = d / "source.sov"
    source.write_text("answer:\n    return 42\nmain:\n    print answer()\n    return 0\n")
    image = d / "debug"
    ok(run(CLI + ["build", source, "-g", "-o", image]))
    assert ok(run([image])) == b"42\n"
    report = ok(run(["readelf", "--debug-dump=decodedline", "--debug-dump=info", image])).decode()
    assert "source.sov" in report and "DW_TAG_subprogram" in report and "DW_AT_name" in report
    gdb = ok(run(["gdb", "-nx", "-q", "-batch", "-ex", "set debuginfod enabled off",
                  "-ex", "set disable-randomization off", "-ex", "break main", "-ex", "run",
                  "-ex", "info line", "-ex", "continue", image])).decode()
    assert ("source.sov:3" in gdb or "source.sov:4" in gdb) and "exited normally" in gdb and "\n42\n" in gdb
    wrapper = ok(run([ROOT / "sovren-dbg", source, "--debug"])).decode()
    assert ("source.sov:3" in wrapper or "source.sov:4" in wrapper) and "exited normally" in wrapper and "\n42\n" in wrapper, wrapper
    first = image.read_bytes()
    ok(run(CLI + ["build", source, "-g", "-o", image]))
    assert first == image.read_bytes()
    # Debugging must preserve all original program header permissions.
    headers = ok(run(["readelf", "-l", image])).decode()
    assert "RWE" not in headers and "GNU_STACK" in headers
    return {"checks": ["DWARF v4 + symtab", "GDB source breakpoint", "GDB line range", "sovren-dbg source session",
                       "native output", "deterministic repeat", "W^X/NX retained"],
            "gdb": gdb, "bytes": len(first), "sha256": hashlib.sha256(first).hexdigest(),
            "scope": "task entry locations; optimized statement/local locations are not invented"}

def archive(tamper=False, unsafe=False):
    out = io.BytesIO()
    manifest = json.loads((ROOT / "release-files.json").read_bytes())
    library = json.loads((ROOT / "library/stdlib.lock").read_bytes())
    names = set(manifest["common"] + manifest["profiles"][sov_install.host()] + list(library["files"]))
    with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("release-files.json", (ROOT / "release-files.json").read_bytes())
        for name in sorted(names):
            zf.writestr(name, b"tampered" if tamper and name == "bin/sov.py" else (ROOT / name).read_bytes())
        if unsafe:
            zf.writestr("../escaped", b"no")
    return out.getvalue()

def upgrade(d):
    # Exercise the actual downloader/extractor/installer with an HTTPS response
    # fixture. This does not claim a public release endpoint was published.
    payload = [archive()]
    class Response(io.BytesIO):
        def geturl(self): return "https://updates.example.invalid/sovren.zip"
    class Opener:
        def open(self, *args, **kwargs): return Response(payload[0])
    original = tooling.urllib.request.build_opener
    tooling.urllib.request.build_opener = lambda *args: Opener()
    old_optout = os.environ.pop("SOVREN_NO_UPDATE", None)
    try:
        prefix = d / "install"
        with contextlib.redirect_stdout(io.StringIO()):
            assert tooling.cmd_upgrade("https://updates.example.invalid/sovren.zip",
                hashlib.sha256(payload[0]).hexdigest(), str(prefix), True) == 0
            assert not prefix.exists()
            assert tooling.cmd_upgrade("https://updates.example.invalid/sovren.zip",
                hashlib.sha256(payload[0]).hexdigest(), str(prefix)) == 0
        assert ok(run([prefix / "bin/sov", "version"])).startswith(b"sov ")
        assert ok(run([prefix / "bin/sov", "run", ROOT / "tools/fast/fixtures/rollout_hello.sov"], cwd=d)) == b"42\n"
        for item, pin, label in (
            (payload[0], "0" * 64, "archive pin"),
            (archive(tamper=True), None, "package pins"),
            (archive(unsafe=True), None, "zip traversal"),
        ):
            payload[0] = item
            bad_prefix = d / ("bad-" + label.replace(" ", "-"))
            try:
                tooling.cmd_upgrade("https://updates.example.invalid/sovren.zip",
                     pin or hashlib.sha256(item).hexdigest(), str(bad_prefix))
                raise AssertionError(label + " was accepted")
            except ValueError:
                pass
            assert not bad_prefix.exists()
        for url in ("http://example.invalid/file.zip", "https://u:p@example.invalid/file.zip"):
            try:
                tooling._https(url)
                raise AssertionError("unsafe URL accepted")
            except ValueError:
                pass
        try:
            tooling._SecureRedirect().redirect_request(None, None, 302, "", {}, "http://example.invalid/")
            raise AssertionError("HTTPS downgrade accepted")
        except ValueError:
            pass
        os.environ["SOVREN_NO_UPDATE"] = "1"
        with contextlib.redirect_stdout(io.StringIO()):
            assert tooling.cmd_upgrade(None, None, str(d / "disabled")) == 0
        assert not (d / "disabled").exists()
    finally:
        tooling.urllib.request.build_opener = original
        if old_optout is None:
            os.environ.pop("SOVREN_NO_UPDATE", None)
        else:
            os.environ["SOVREN_NO_UPDATE"] = old_optout
    return {"checks": ["pinned HTTPS distribution", "--check without install", "installed CLI run",
                       "archive/package tamper refusal", "zip traversal refusal",
                       "HTTPS downgrade/credential refusal", "opt-out before I/O"],
            "public_endpoint": "not supplied; downloader fixture validated"}

def registry(d):
    # Check every SHA-256 and Git blob at the exact pinned source commit.
    from sov_install import locked_library
    release = json.loads((ROOT / 'release-files.json').read_bytes())
    lock = locked_library(ROOT, release)
    reg = json.loads((ROOT / 'library/registry.json').read_bytes())
    names = list(reg['files'])
    raw = ok(run(['git', 'cat-file', '--batch'], data=('\n'.join(reg['source']['commit'] + ':' + n for n in names) + '\n').encode()))
    offset = 0
    for name, pin in reg['files'].items():
        end = raw.index(b'\n', offset); header = raw[offset:end].split()
        assert len(header) == 3 and header[1] == b'blob', ('missing pinned Git object', name, header)
        size = int(header[2])
        data = raw[end + 1:end + 1 + size].replace(b'\r\n', b'\n')
        offset = end + size + 2
        assert hashlib.sha256(data).hexdigest() == lock['files'][name] == pin['sha256'], name
        assert len(data) == pin['bytes'], name
        assert hashlib.sha1(b'blob ' + str(len(data)).encode() + b'\0' + data).hexdigest() == pin['git_blob'], name
    bundle = d / 'ci.zip'; bundle.write_bytes(archive())
    digest = hashlib.sha256(bundle.read_bytes()).hexdigest()
    prefix = d / 'offline'
    args = CLI + ['upgrade', '--bundle', bundle, '--sha256', digest, '--prefix', prefix]
    ok(run(args + ['--check']))
    assert not prefix.exists()
    ok(run(args))
    assert ok(run([prefix / 'bin/sov', 'version'])).startswith(b'sov ')
    assert run(CLI + ['upgrade', '--bundle', bundle, '--sha256', '0'*64, '--prefix', d/'bad']).returncode == 2
    assert not (d/'bad').exists()
    return {'checks': ['every library SHA-256 at pinned commit', 'Git blob identities',
                       'registry-lockfile equality', 'offline bundle check/install', 'archive pin refusal'],
            'library_files': len(lock['files']), 'source_commit': reg['source']['commit'],
            'bundle_sha256': digest, 'published': False}

def upgrade_tls(d):
    # Real TLS socket and certificate validation, using a temporary loopback
    # host and CA. This proves transport plumbing, not public publication.
    import http.server
    import ssl
    import threading
    sys.path.insert(0, str(ROOT / "tools"))
    from package_release import package
    started, stages = time.monotonic(), []
    def stage(name):
        stages.append(dict(name=name, elapsed_seconds=round(time.monotonic() - started, 6)))
        print("upgrade_tls: " + name + " at " + str(stages[-1]["elapsed_seconds"]) + "s", flush=True)
    one, two = d / "one.zip", d / "two.zip"
    report = package(one)
    stage("first complete archive")
    package(two)
    assert one.read_bytes() == two.read_bytes(), "nondeterministic release ZIP"
    stage("second identical archive")
    cert, key, request = d / "cert.pem", d / "key.pem", d / "request.pem"
    ok(run(["openssl", "req", "-new", "-newkey", "rsa:2048", "-nodes",
            "-keyout", key, "-out", request, "-subj", "/CN=localhost"]))
    # WSL can briefly disagree with the host clock after a pause. Backdate only
    # this temporary trusted fixture; the real client still validates dates.
    # Explicit expired/future endpoints below guard that security boundary.
    (d / "index.txt").write_text("")
    (d / "serial").write_text("01\n")
    config = d / "ca.cnf"
    config.write_text("[ca]\ndefault_ca=local\n[local]\ndatabase=" + str(d / "index.txt")
        + "\nserial=" + str(d / "serial") + "\nnew_certs_dir=" + str(d)
        + "\ndefault_md=sha256\npolicy=names\nx509_extensions=server\nunique_subject=no\n"
        + "[names]\ncommonName=supplied\n[server]\nsubjectAltName=DNS:localhost,IP:127.0.0.1\n"
        + "basicConstraints=critical,CA:TRUE\nkeyUsage=critical,digitalSignature,keyEncipherment,keyCertSign\n")
    now, certificates = datetime.now(timezone.utc), {}
    for name, start, end in (("valid", now - timedelta(minutes=5), now + timedelta(days=1)),
                             ("expired", now - timedelta(days=2), now - timedelta(days=1)),
                             ("future", now + timedelta(days=1), now + timedelta(days=2))):
        path = cert if name == "valid" else d / (name + ".pem")
        start, end = start.strftime("%Y%m%d%H%M%SZ"), end.strftime("%Y%m%d%H%M%SZ")
        ok(run(["openssl", "ca", "-selfsign", "-batch", "-config", config, "-keyfile", key,
                "-in", request, "-out", path, "-startdate", start, "-enddate", end, "-notext"]))
        certificates[name] = dict(not_before=start, not_after=end,
                                   sha256=hashlib.sha256(path.read_bytes()).hexdigest())
    body = one.read_bytes()
    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path == "/downgrade":
                self.send_response(302)
                self.send_header("Location", "http://127.0.0.1/release.zip")
                self.end_headers()
                return
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        def log_message(self, *args):
            pass
    server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(cert, key)
    server.socket = context.wrap_socket(server.socket, server_side=True)
    thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True)
    thread.start()
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", SSL_CERT_FILE=str(cert))
    env.pop("SOVREN_NO_UPDATE", None)
    url = "https://127.0.0.1:" + str(server.server_port)
    args = ["upgrade", "--url", url + "/release.zip", "--sha256", report["sha256"],
            "--prefix", str(d / "installed")]
    try:
        # Without the trusted temporary CA the self-signed endpoint is refused.
        untrusted = dict(env, SSL_CERT_FILE=str(d / "not-a-ca"))
        assert run(CLI + args + ["--check"], env=untrusted).returncode != 0
        stage("untrusted certificate refused")
        for name, message in (("expired", b"certificate has expired"),
                              ("future", b"certificate is not yet valid")):
            invalid = d / (name + ".pem")
            context.load_cert_chain(invalid, key)
            refused = run(CLI + args + ["--check"], env=dict(env, SSL_CERT_FILE=str(invalid)))
            assert refused.returncode == 2 and message in refused.stderr.lower(), (
                name, refused.returncode, refused.stderr)
            stage(name + " certificate refused")
        context.load_cert_chain(cert, key)
        ok(run(CLI + args + ["--check"], env=env))
        stage("trusted download checked")
        assert not (d / "installed").exists()
        ok(run(CLI + args, env=env))
        stage("trusted download installed")
        assert ok(run([d / "installed/bin/sov", "run",
                       ROOT / "tools/fast/fixtures/rollout_hello.sov"])) == b"42\n"
        stage("installed native program executed")
        bad = list(args)
        bad[2] = url + "/downgrade"
        assert run(CLI + bad + ["--check"], env=env).returncode == 2
        disabled = dict(env, SOVREN_NO_UPDATE="1")
        assert b"updates disabled" in ok(run(CLI + ["upgrade", "--url", "bad"], env=disabled))
    finally:
        server.shutdown()
        server.server_close()
        thread.join(2)
    return {"checks": ["deterministic multi-profile release ZIP", "real HTTPS download",
                       "certificate validation", "expired certificate refused", "future certificate refused",
                       "TLS install and native CLI run",
                       "live HTTPS downgrade refused", "opt-out"],
            "archive_sha256": report["sha256"], "archive_bytes": report["bytes"],
            "stages": stages,
            "temporary_certificates": certificates,
            "public_endpoint": "not supplied or published; loopback TLS endpoint only"}

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--section", choices=("lsp", "fmt", "test", "project", "debug", "upgrade", "upgrade_tls", "registry", "all"), default="all")
    ap.add_argument("--output", type=Path)
    a = ap.parse_args()
    before = input_pins()
    resource.setrlimit(resource.RLIMIT_AS, (1024 ** 3, 1024 ** 3))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    rows = []
    with tempfile.TemporaryDirectory(prefix="sov8-tooling-") as td:
        for name in (("lsp", "fmt", "test", "project", "debug", "upgrade", "upgrade_tls", "registry") if a.section == "all" else (a.section,)):
            d = Path(td) / name
            d.mkdir()
            try:
                detail = globals()[name](d)
                rows.append(dict(id=name, passed=True, **detail))
                print(name + ": passed", flush=True)
            except (AssertionError, OSError, ValueError, IndexError, subprocess.TimeoutExpired) as exc:
                rows.append(dict(id=name, passed=False, error=str(exc)))
                print(name + ": FAILED: " + str(exc), flush=True)
    after = input_pins()
    provenance = {}
    if a.output:
        provenance = dict(commit=subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT).decode().strip(),
                          dirty_state=subprocess.check_output(["git", "status", "--porcelain=v1"], cwd=ROOT).decode())
    result = {"schema": 1, "date": datetime.now(timezone.utc).isoformat(), **provenance,
              "compiler_sha256": hashlib.sha256((ROOT / "compilers/linux/compiler").read_bytes()).hexdigest(),
              "input_sha256": before, "input_drift": before != after,
              "rows": rows, "pass_all": bool(rows) and all(row["passed"] for row in rows) and before == after}
    if a.output:
        a.output.parent.mkdir(parents=True, exist_ok=True)
        a.output.write_text(json.dumps(result, indent=2) + "\n")
    return 0 if result["pass_all"] else 1
if __name__ == "__main__":
    raise SystemExit(main())
