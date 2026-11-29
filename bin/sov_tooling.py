"""Stateless source formatting, stdio LSP, projects and pinned distribution."""
from pathlib import Path, PurePosixPath
from urllib.parse import unquote, urlparse
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import urllib.request
import zipfile

ROOT = Path(__file__).resolve().parents[1]
MAX_MESSAGE = 16 * 1024 * 1024
KEYWORDS = {
    "return": "Return a value from the current task.",
    "if": "Begin an indented conditional block. Use 'if not' for its else branch.",
    "as long as": "Repeat an indented block while the condition holds.",
    "leave": "Leave the innermost loop.",
    "use": "Import a library module at column zero.",
    "include": "Include a source file at column zero.",
    "private": "Keep a module definition private.",
    "mod": "Bind a file-local module alias; only pub declarations are exported.",
    "pub": "Export a module task or global cell.",
    "immutable": "Declare a fresh binding that cannot be reassigned.",
    "unsafe": "Begin an explicit unchecked block.",
    "defer": "Schedule a statement at scope exit.",
    "scoped": "Restore the arena cursor when this block exits.",
    "secret": "Declare a locked, non-dumpable local, wiped on exit.",
    "match": "Dispatch to indented named arms.",
    "enum": "Declare named variants in an indented block.",
    "print": "Write the value and a newline.",
}
DECL = re.compile(r"^(\s*)(?:(?:private|pub)\s+)?([A-Za-z_]\w*)(?:[ \t]+([^:#]*))?:[ \t]*(?:#.*)?$")
TOP_DECL = re.compile(r"^(?:(private|pub)\s+)?([A-Za-z_]\w*)(?:[ \t]+([^:#]*))?:[ \t]*(.*)$")

def _code(line):
    quote, escape = None, False
    for i, ch in enumerate(line):
        if quote:
            if escape:
                escape = False
            elif ch == "\\":
                escape = True
            elif ch == quote:
                quote = None
        elif ch == "#":
            return line[:i], False
        elif ch in "'\"":
            quote = ch
    return line, quote is not None

def _units(s):
    return len(s.encode("utf-16-le")) // 2

def _column(s, col):
    if not isinstance(col, int) or col < 0:
        raise ValueError("invalid UTF-16 character position")
    units = 0
    for i, ch in enumerate(s):
        if units == col:
            return i
        units += 2 if ord(ch) > 0xffff else 1
        if units > col:
            raise ValueError("position splits a UTF-16 surrogate pair")
    if units == col:
        return len(s)
    raise ValueError("position exceeds line length")

def _offset(text, pos):
    line = pos.get("line")
    if not isinstance(line, int) or line < 0:
        raise ValueError("invalid line position")
    lines = text.splitlines(keepends=True)
    if not lines or text.endswith(("\n", "\r")):
        lines.append("")
    if line >= len(lines):
        raise ValueError("position exceeds document")
    return sum(map(len, lines[:line])) + _column(lines[line].rstrip("\r\n"), pos.get("character", 0))

def _end(text):
    lines = text.split("\n")
    return {"line": len(lines) - 1, "character": _units(lines[-1].rstrip("\r"))}

def _range(line, start, end):
    return {"start": {"line": line, "character": start},
            "end": {"line": line, "character": end}}

def _fmt_code(code):
    # Token boundaries are preserved: quoted bytes, multi-byte operators,
    # qualified names and decimal/exponent literals are indivisible.
    tokens = re.findall(r"\"(?:\\.|[^\"\\])*\"|'(?:\\.|[^'\\])*'|(?:[0-9]+\.[0-9]*|\.[0-9]+)(?:[eE][+-]?[0-9]+)?|[0-9]+(?:[eE][+-]?[0-9]+)?|[A-Za-z_]\w*|>>>|<<|>>|<=|>=|!=|==|[^\s]", code)
    if not tokens:
        return ""
    if tokens[0] in ("use", "mod", "include"):
        # Paths may contain '/', '.', '-' and quoted spaces.
        return "".join(part if part.startswith(("\"", "\'")) else re.sub(r"[ \t]+", " ", part)
                       for part in re.split(r"(\"(?:\\.|[^\"\\])*\"|\x27(?:\\.|[^\x27\\])*\x27)", code.strip()))
    out, previous, unary = "", "", False
    operators = {"+", "-", "*", "/", "%", "=", "!=", "==", "<", ">", "<=", ">=", "<<", ">>", ">>>", "&", "|", "^"}
    prefix = {"return", "print", "if", "match", "not", "and", "or", "is", "raise", "await"}
    for token in tokens:
        is_unary = token in ("-", "+", "~") and (not previous or previous in operators | prefix | {"(", "[", ",", ":"})
        tight = (not out or token in (":", ",", ")", "]", ".", "?") or
                 previous in ("(", "[", ".") or unary or
                 token in ("(", "[") and previous not in prefix and
                 (previous[-1:].isalnum() or previous in (")", "]", "_")))
        out += ("" if tight else " ") + token
        previous, unary = token, is_unary
    return out

def _fmt_text(text):
    problems = _diagnostics(text)
    if problems:
        first = problems[0]
        pos = first["range"]["start"]
        raise ValueError(str(pos["line"] + 1) + ":" + str(pos["character"] + 1) + ": " + first["message"])
    out, stack = [], [0]
    seen = False
    for line_no, line in enumerate(text.splitlines(), 1):
        code, _ = _code(line)
        line = line.rstrip(" \t\r")
        if not line:
            if out and out[-1]:
                out.append("")
            continue
        indent = len(line) - len(line.lstrip(" "))
        if not code.strip():
            depth = sum(n <= indent for n in stack[1:])
            formatted = line[indent:]
        else:
            if not seen and indent:
                raise ValueError(str(line_no) + ": first statement must start at column zero")
            seen = True
            if indent < stack[-1] and indent not in stack:
                raise ValueError(str(line_no) + ": dedent does not match an enclosing block")
            while indent < stack[-1]:
                stack.pop()
            if indent > stack[-1]:
                stack.append(indent)
            depth = len(stack) - 1
            formatted = _fmt_code(code[indent:])
            comment = line[len(code):]
            if comment:
                formatted += "  " + comment
        out.append("    " * depth + formatted)
    while out and not out[-1]:
        out.pop()
    return "\n".join(out) + "\n" if out else ""

def _sov_files(path):
    if path.is_symlink():
        return []
    if path.is_file():
        return [path] if path.suffix == ".sov" else []
    if not path.is_dir():
        return []
    out = []
    for base, dirs, files in os.walk(path, followlinks=False):
        dirs[:] = sorted(d for d in dirs if d not in (".git", "work", "outputs", "node_modules")
                         and not Path(base, d).is_symlink())
        out.extend(Path(base, f) for f in sorted(files) if f.endswith(".sov") and not Path(base, f).is_symlink())
    return sorted(out)

def cmd_fmt(path, check):
    if path == "-":
        try:
            text = sys.stdin.read()
            new = _fmt_text(text)
        except ValueError as exc:
            print("sov fmt: " + str(exc), file=sys.stderr)
            return 2
        if not check:
            sys.stdout.write(new)
        return int(check and text != new)
    files = _sov_files(Path(path))
    if not files:
        print("sov fmt: no .sov files under " + path, file=sys.stderr)
        return 2
    changed, failed = 0, False
    for p in files:
        try:
            text = p.read_bytes().decode("utf-8")
            new = _fmt_text(text)
            if text != new:
                changed += 1
                if check:
                    print(str(p) + ": needs formatting")
                else:
                    p.write_bytes(new.encode("utf-8"))
                    print("formatted " + str(p))
        except (OSError, ValueError) as exc:
            print(str(p) + ": " + str(exc), file=sys.stderr)
            failed = True
    return 2 if failed else int(check and changed > 0)

def _word_at(text, line, col):
    lines = text.splitlines()
    if not isinstance(line, int) or not 0 <= line < len(lines):
        return ""
    s = lines[line]
    try:
        a = _column(s, col)
    except ValueError:
        return ""
    l = r = a
    while l and (s[l - 1].isalnum() or s[l - 1] == "_"):
        l -= 1
    while r < len(s) and (s[r].isalnum() or s[r] == "_"):
        r += 1
    return s[l:r]

def _diagnostics(text):
    out = []
    def add(ln, line, at, width, message):
        col = _units(line[:at])
        out.append({"range": _range(ln, col, col + width), "severity": 1,
                    "source": "sovren", "message": message})
    for ln, line in enumerate(text.splitlines()):
        code, open_string = _code(line)
        indent = len(line) - len(line.lstrip())
        if "\t" in line[:indent]:
            add(ln, line, line.index("\t"), 1, "use spaces for indentation")
        if code[indent:].startswith("use:"):
            add(ln, line, indent, 4, "removed syntax 'use:': use one 'use <module>' line")
        if indent and re.fullmatch(r"emit\s*:\s*", code[indent:]):
            add(ln, line, indent, 4, "removed syntax 'emit:': write explicit statements")
        if re.match(r"[A-Za-z_]\w*\s*=(?!=)", code[indent:]):
            add(ln, line, indent, 1, "removed assignment form: use name: expression")
        if re.match(r"<[^>]+>\s*:", code[indent:]):
            add(ln, line, indent, 1, "removed value block: write explicit statements")
        if indent and re.match(r"(use|include)\s", code[indent:]):
            add(ln, line, indent, 3, "use/include directives must start at column zero")
        quote, escaped = None, False
        for i, ch in enumerate(code):
            if quote:
                if escaped:
                    escaped = False
                elif ch == "\\":
                    escaped = True
                elif ch == quote:
                    quote = None
            elif ch in "'\"":
                quote = ch
            elif code[i:i + 2] in ("->", ";;"):
                token = code[i:i + 2]
                add(ln, line, i, 2, "removed syntax '" + token + "': put the body on following indented lines")
        if open_string:
            add(ln, line, len(line), 0, "unterminated string literal")
    return out

def _declarations(text):
    out = []
    for i, line in enumerate(text.splitlines()):
        code, _ = _code(line)
        m = DECL.match(code)
        if not m or m[2] in ("enum", "unsafe"):
            continue
        at = m.start(2)
        start = _units(line[:at])
        out.append({"name": m[2], "kind": 12 if not m[1] else 13,
                    "range": _range(i, 0, _units(line)),
                    "selectionRange": _range(i, start, start + _units(m[2]))})
    return out

def _symloc(text, word, position=None):
    if not word:
        return None
    lines = text.splitlines()
    line_no = (position or {}).get("line", len(lines))
    top = []
    for i, line in enumerate(lines):
        m = DECL.match(_code(line)[0])
        if m and not m[1] and m[2] not in ("enum", "unsafe"):
            top.append((i, m))
    enclosing = [(i, m) for i, m in top if i <= line_no]
    if enclosing:
        start, header = enclosing[-1]
        finish = next((i for i, _ in top if i > start), len(lines))
        if line_no < finish:
            local = re.compile(r"^([ \t]+)(?:(?:secret|immutable)\s+)?(" + re.escape(word) + r")\s*:")
            for i in range(start + 1, min(line_no, finish - 1) + 1):
                m = local.match(_code(lines[i])[0])
                if m:
                    at = m.start(2)
                    return {"uri": "", "range": _range(i, _units(lines[i][:at]), _units(lines[i][:at]) + _units(word))}
            # Parameters are task-local definitions too.
            for m in re.finditer(r"[A-Za-z_]\w*", _code(lines[start])[0]):
                if m[0] == word and m.start() >= header.end(2):
                    return {"uri": "", "range": _range(start, _units(lines[start][:m.start()]), _units(lines[start][:m.end()]))}
    global_decl = re.compile(r"^(?:(?:private|pub)[ \t]+)?(" + re.escape(word) + r")(?:[ \t]+[^:#]+)?:")
    for i, line in enumerate(lines):
        m = global_decl.match(_code(line)[0])
        if m:
            return {"uri": "", "range": _range(i, _units(line[:m.start(1)]), _units(line[:m.end(1)]))}
    return None

def _send(obj):
    data = json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    sys.stdout.buffer.write(b"Content-Length: " + str(len(data)).encode() + b"\r\n\r\n" + data)
    sys.stdout.buffer.flush()

def _read_msg():
    headers = {}
    total = 0
    while True:
        line = sys.stdin.buffer.readline(8193)
        if not line:
            return None
        total += len(line)
        if total > 16384 or len(line) > 8192:
            raise ValueError("LSP header exceeds limit")
        if line in (b"\r\n", b"\n"):
            break
        key, sep, value = line.decode("ascii").partition(":")
        key = key.strip().lower()
        if not sep or key in headers:
            raise ValueError("malformed or duplicate LSP header")
        headers[key] = value.strip()
    n = int(headers.get("content-length", "-1"))
    if not 0 < n <= MAX_MESSAGE:
        raise ValueError("invalid LSP content length")
    chunks = bytearray()
    while len(chunks) < n:
        chunk = sys.stdin.buffer.read(n - len(chunks))
        if not chunk:
            raise ValueError("truncated LSP body")
        chunks.extend(chunk)
    obj = json.loads(chunks)
    if not isinstance(obj, dict):
        raise ValueError("LSP request must be an object")
    return obj

def _file_uri(uri):
    p = urlparse(uri)
    if p.scheme != "file" or p.netloc not in ("", "localhost"):
        return None
    path = urllib.request.url2pathname(p.path)
    return Path(path)

def _compiler_diagnostics(uri, text):
    """Compile the current buffer in a fresh process; retain no source/result cache."""
    path = _file_uri(uri)
    if path is None or not path.parent.is_dir():
        return []
    try:
        from sov import _compiler, _host
        compiler = _compiler(_host())
    except (SystemExit, OSError, ValueError) as exc:
        return [{"range": _range(0, 0, 0), "severity": 3, "source": "sovren",
                 "message": "Semantic diagnostics unavailable: " + str(exc)}]
    temporary = None
    try:
        # A sibling overlay preserves the original source's relative includes.
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", newline="\n",
                prefix=".sov-lsp-", suffix=".sov", dir=path.parent, delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(text)
        with tempfile.TemporaryDirectory(prefix="sov-lsp-output-") as output:
            result = subprocess.run([*compiler, str(temporary), "-o", str(Path(output) / "image")],
                    cwd=ROOT, capture_output=True, timeout=15,
                    env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
        diagnostics = []
        lines = text.splitlines() or [""]
        stderr = result.stderr.decode("utf-8", errors="replace")
        for match in re.finditer(r"(?m)^(.+?):(\d+):(\d+): (error|warning): (.+)$", stderr):
            filename, lineno, column, level, message = match.groups()
            line = min(max(int(lineno) - 1, 0), len(lines) - 1)
            # Native diagnostics count UTF-8 bytes; LSP positions count UTF-16.
            prefix = lines[line].encode("utf-8")[:max(int(column) - 1, 0)]
            start = _units(prefix.decode("utf-8", errors="ignore"))
            end = min(start + 1, _units(lines[line]))
            if Path(filename).resolve() != temporary.resolve():
                message = filename + ":" + lineno + ": " + message
            diagnostics.append({"range": _range(line, start, max(start, end)),
                    "severity": 1 if level == "error" else 2, "source": "sovren", "message": message})
        if diagnostics or result.returncode == 0:
            return diagnostics
        return [{"range": _range(0, 0, 0), "severity": 1, "source": "sovren",
                 "message": stderr.strip() or "Compiler rejected this buffer (exit " + str(result.returncode) + ")"}]
    except (OSError, subprocess.TimeoutExpired) as exc:
        return [{"range": _range(0, 0, 0), "severity": 3, "source": "sovren",
                 "message": "Semantic diagnostics unavailable: " + str(exc)}]
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)

def _document_diagnostics(uri, text):
    lexical = _diagnostics(text)
    return lexical if lexical else _compiler_diagnostics(uri, text)

def _workspace_roots(params):
    roots = []
    folders = params.get("workspaceFolders") or []
    if isinstance(folders, list):
        for folder in folders:
            if isinstance(folder, dict):
                path = _file_uri(folder.get("uri", ""))
                if path and path.is_dir():
                    roots.append(path.resolve())
    if not roots:
        path = _file_uri(params.get("rootUri", ""))
        if path and path.is_dir():
            roots.append(path.resolve())
    if not roots and isinstance(params.get("rootPath"), str):
        path = Path(params["rootPath"])
        if path.is_dir():
            roots.append(path.resolve())
    return list(dict.fromkeys(roots))

def _source_imports(uri, text, cache=None):
    path = _file_uri(uri)
    if path is None:
        return []
    cache = {} if cache is None else cache
    imports = []
    for line in text.splitlines():
        match = re.match(r"^(use|mod|include)\s+([^\s#]+)\s*$", _code(line)[0])
        if not match:
            continue
        kind, name = match.groups()
        module = name[:-4] if name.endswith(".sov") else name
        if kind == "use":
            candidates = [ROOT / "library" / (module + ".sov")]
        elif kind == "mod":
            candidates = [path.parent / (module + ".sov")]
        else:
            candidates = [path.parent / name, ROOT / name, ROOT / "library" / name]
        target = None
        for candidate in candidates:
            key = str(candidate)
            if key not in cache:
                try:
                    cache[key] = candidate.resolve().as_uri() if candidate.is_file() else None
                except OSError:
                    cache[key] = None
            if cache[key]:
                target = cache[key]
                break
        if target:
            imports.append(dict(kind=kind, alias=PurePosixPath(module).name, uri=target))
    return imports

def _workspace_texts(roots, docs):
    """Read the bounded .sov workspace view, overlaying open editor buffers."""
    texts = {}
    for root in roots:
        for path in _sov_files(root):
            uri = path.resolve().as_uri()
            if uri in docs:
                texts[uri] = docs[uri]
                continue
            try:
                if path.stat().st_size <= MAX_MESSAGE:
                    texts[uri] = path.read_text(encoding="utf-8")
            except (OSError, UnicodeError):
                continue
    for uri, text in docs.items():
        if _file_uri(uri) is not None:
            texts[uri] = text
    # Explicit dependencies may be outside the workspace folders, including
    # the installed library. Do not substitute unrelated workspace names.
    pending, seen, cache = list(texts), set(), {}
    while pending:
        uri = pending.pop()
        if uri in seen:
            continue
        seen.add(uri)
        for imported in _source_imports(uri, texts[uri], cache):
            target = imported["uri"]
            if target not in texts:
                path = _file_uri(target)
                try:
                    if path.stat().st_size > MAX_MESSAGE:
                        continue
                    texts[target] = docs[target] if target in docs else path.read_text(encoding="utf-8")
                except (OSError, UnicodeError):
                    continue
                if len(texts) > 8192:
                    raise ValueError("workspace dependency graph exceeds 8192 files")
                pending.append(target)
    return texts

def _function_ranges(text):
    lines = text.splitlines()
    tasks = []
    for i, line in enumerate(lines):
        m = DECL.match(_code(line)[0])
        if m and not m[1] and m[2] not in ("enum", "struct", "trait", "impl", "unsafe"):
            tasks.append((i, m))
    out = []
    for index, (start, header) in enumerate(tasks):
        end = next((i for i in range(start + 1, len(lines)) if _code(lines[i])[0].strip()
                    and not lines[i][0].isspace()), len(lines))
        params = set(re.findall(r"[A-Za-z_]\w*", header[3] or ""))
        locals_ = {}
        for line_no in range(start + 1, end):
            m = re.match(r"^\s+(?:(?:secret|immutable)\s+)?([A-Za-z_]\w*)\s*:", _code(lines[line_no])[0])
            if m:
                locals_.setdefault(m[1], []).append(line_no)
        out.append({"start": start, "end": end, "name": header[2],
                    "params": params, "locals": locals_})
    return lines, out

def _identifier_occurrences(line):
    """Yield ASCII-start identifiers while ignoring strings and comments."""
    i, quote, escaped = 0, None, False
    while i < len(line):
        ch = line[i]
        if quote:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == quote:
                quote = None
            i += 1
            continue
        if ch == "#":
            return
        if ch in "'\"":
            quote = ch
            i += 1
            continue
        if ch == "_" or ch.isascii() and ch.isalpha():
            j = i + 1
            while j < len(line) and (line[j] == "_" or line[j].isalnum()):
                j += 1
            yield line[i:j], i, j
            i = j
            continue
        i += 1

def _global_declarations(texts, word):
    result = []
    for uri, text in texts.items():
        lines = text.splitlines()
        for line_no, line in enumerate(lines):
            m = TOP_DECL.match(_code(line)[0])
            if m and m[2] == word and word not in ("enum", "struct", "trait", "impl", "unsafe"):
                at = m.start(2)
                col = _units(line[:at])
                result.append({"uri": uri, "line": line_no, "visibility": m[1] or "",
                               "declaration_kind": "cell" if m[4].strip() else "task",
                               "range": _range(line_no, col, col + _units(word))})
    return result

def _workspace_index(texts):
    cache, index = {}, {}
    for uri, text in texts.items():
        lines, tasks = _function_ranges(text)
        declarations = {}
        for line_no, line in enumerate(lines):
            match = TOP_DECL.match(_code(line)[0])
            if match and match[2] not in ("enum", "struct", "trait", "impl", "unsafe"):
                col = _units(line[:match.start(2)])
                declarations.setdefault(match[2], []).append(dict(uri=uri, line=line_no,
                    visibility=match[1] or "", declaration_kind="cell" if match[4].strip() else "task",
                    range=_range(line_no, col, col + _units(match[2]))))
        index[uri] = dict(text=text, lines=lines, tasks=tasks, imports=_source_imports(uri, text, cache),
                          declarations=declarations)
    return index

def _owned_sources(index, uri, seen=None):
    seen = set() if seen is None else seen
    if uri in seen or uri not in index:
        return []
    seen.add(uri)
    result = [uri]
    for imported in index[uri]["imports"]:
        if imported["kind"] == "include":
            result += _owned_sources(index, imported["uri"], seen)
    return result

def _visible_declarations(index, uri, word, export_mode=None, seen=None):
    seen = set() if seen is None else set(seen)
    if uri in seen:
        return []
    seen.add(uri)
    owners = _owned_sources(index, uri)
    own = [d for owner in owners for d in index[owner]["declarations"].get(word, [])]
    if own:
        if export_mode == "mod":
            own = [d for d in own if d["visibility"] == "pub"]
        elif export_mode == "use":
            own = [d for d in own if d["visibility"] != "private"]
        return own
    return [d for owner in owners for imported in index[owner]["imports"] if imported["kind"] == "use"
            for d in _visible_declarations(index, imported["uri"], word, "use", seen)]

def _token_context(text, word, position):
    lines = text.splitlines()
    line_no = position.get("line", 0)
    if not isinstance(line_no, int) or not 0 <= line_no < len(lines):
        return None, None
    line = lines[line_no]
    column = _column(line, position["character"]) if "character" in position else None
    for token, start, end in _identifier_occurrences(line):
        if token == word and (column is None or start <= column <= end):
            alias = re.search(r"([A-Za-z_]\w*)\s*\.\s*$", line[:start])
            return alias[1] if alias else None, line[end:].lstrip().startswith("(")
    return None, None

def _resolve_workspace_symbol(texts, uri, word, position, index=None):
    if not word:
        return None, "no symbol at the requested position"
    index = _workspace_index(texts) if index is None else index
    text = texts.get(uri)
    alias, called = _token_context(text or "", word, position)
    if called is None:
        return None, "no source identifier at the requested position"
    if text is not None and re.match(r"^(use|mod|include)\s", _code(text.splitlines()[position.get("line", 0)])[0]):
        return None, "module-path rename is not a symbol rename"
    if alias:
        declarations = [d for owner in _owned_sources(index, uri) for imported in index[owner]["imports"]
                        if imported["kind"] in ("mod", "use") and imported["alias"] == alias
                        for d in _visible_declarations(index, imported["uri"], word, imported["kind"])]
    else:
        declarations = _visible_declarations(index, uri, word)
    declarations = list({(d["uri"], d["line"], d["range"]["start"]["character"]): d for d in declarations}.values())
    if text is not None and not alias and not called:
        location = _symloc(text, word, position)
        if location:
            line_no = location["range"]["start"]["line"]
            lines, tasks = index[uri]["lines"], index[uri]["tasks"]
            task = next((x for x in reversed(tasks) if x["start"] <= line_no < x["end"]), None)
            if task and (line_no > task["start"] or word in task["params"]):
                starts = task["locals"].get(word, [])
                if word not in task["params"] and any(d["declaration_kind"] == "cell" for d in declarations):
                    starts = []
                if line_no > task["start"] and starts and line_no not in starts:
                    visible = min((n for n in starts if n <= line_no), default=None)
                    if visible is not None:
                        return {"kind": "local", "uri": uri, "start": task["start"],
                                "end": task["end"], "visible": visible,
                                "definition": location["range"]}, None
                if word in task["params"] or starts:
                    visible = task["start"] if word in task["params"] else min(starts)
                    return {"kind": "local", "uri": uri, "start": task["start"],
                            "end": task["end"], "visible": visible,
                            "definition": location["range"]}, None
    if len(declarations) == 1:
        return {"kind": "global", "declarations": declarations}, None
    if len(declarations) > 1:
        return None, "symbol is ambiguous between visible modules"
    return None, "symbol is not visible from this module"

def _symbol_references(texts, word, scope, include_declaration):
    out, index = [], _workspace_index(texts)
    for uri, text in texts.items():
        lines, tasks = _function_ranges(text)
        if scope["kind"] == "local" and scope["uri"] != uri:
            continue
        local_scope = scope["kind"] == "local"
        declaration = scope["definition"] if local_scope else None
        global_decl_ranges = { (d["uri"], d["line"], d["range"]["start"]["character"])
                               for d in scope.get("declarations", []) }
        for line_no, line in enumerate(lines):
            task = next((x for x in reversed(tasks) if x["start"] <= line_no < x["end"]), None)
            if local_scope and not scope["start"] <= line_no < scope["end"]:
                continue
            if local_scope and line_no < scope["visible"]:
                continue
            for token, start, end in _identifier_occurrences(line):
                if token != word:
                    continue
                col = _units(line[:start])
                resolved, _ = _resolve_workspace_symbol(texts, uri, word, {"line": line_no, "character": col}, index)
                if not resolved or resolved["kind"] != scope["kind"]:
                    continue
                if local_scope:
                    if resolved["uri"] != scope["uri"] or resolved["definition"] != scope["definition"]:
                        continue
                elif resolved["declarations"][0]["uri"] != scope["declarations"][0]["uri"] or resolved["declarations"][0]["range"] != scope["declarations"][0]["range"]:
                    continue
                loc = {"uri": uri, "range": _range(line_no, col, _units(line[:end]))}
                is_decl = (uri, line_no, col) in global_decl_ranges
                if declaration and uri == scope["uri"]:
                    is_decl = loc["range"] == declaration
                if is_decl and not include_declaration:
                    continue
                out.append(loc)
    return out

def _workspace_symbols(texts, query):
    query = query.casefold()
    out = []
    for uri, text in texts.items():
        for item in _declarations(text):
            if query not in item["name"].casefold():
                continue
            out.append({"name": item["name"], "kind": item["kind"],
                        "location": {"uri": uri, "range": item["selectionRange"]}})
    out.sort(key=lambda item: (item["name"].casefold(), item["location"]["uri"],
                               item["location"]["range"]["start"]["line"]))
    return out

def cmd_lsp():
    docs, versions, roots, shutdown, started = {}, {}, [], False, False
    while True:
        try:
            msg = _read_msg()
        except json.JSONDecodeError:
            _send({"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "parse error"}})
            continue
        except (ValueError, UnicodeError) as exc:
            print("sov lsp: " + str(exc), file=sys.stderr)
            return 2
        if msg is None:
            return 0
        if (msg.get("jsonrpc") != "2.0" or not isinstance(msg.get("method"), str)
                or ("params" in msg and not isinstance(msg["params"], dict))):
            _send({"jsonrpc": "2.0", "id": msg.get("id"),
                   "error": {"code": -32600, "message": "invalid request"}})
            continue
        method, mid = msg.get("method", ""), msg.get("id")
        params = msg.get("params") or {}
        result, error = None, None
        try:
            if method == "exit":
                return 0 if shutdown else 1
            if shutdown:
                if mid is not None:
                    error = (-32600, "server has shut down")
            elif not started and method != "initialize":
                if mid is not None:
                    error = (-32002, "server is not initialized")
            elif method == "initialize" and started:
                error = (-32600, "server is already initialized")
            elif method == "initialize":
                roots = _workspace_roots(params)
                started = True
                result = {"capabilities": {
                    "positionEncoding": "utf-16",
                    "textDocumentSync": {"openClose": True, "change": 2},
                    "hoverProvider": True, "definitionProvider": True,
                    "documentFormattingProvider": True, "documentSymbolProvider": True,
                    "referencesProvider": True, "renameProvider": True,
                    "workspaceSymbolProvider": True,
                    "completionProvider": {"triggerCharacters": ["."]}},
                    "workspace": {"workspaceFolders": {"supported": True,
                                                               "changeNotifications": False}},
                    "serverInfo": {"name": "sov-lsp", "version": "0.1.0"}}
            elif method == "shutdown":
                shutdown = True
            elif method in ("initialized", "$/cancelRequest", "textDocument/didSave"):
                pass
            elif method in ("textDocument/didOpen", "textDocument/didChange"):
                td = params["textDocument"]
                uri = td["uri"]
                version = td.get("version", 0)
                if method.endswith("didOpen"):
                    docs[uri] = td["text"]
                    if not roots:
                        path = _file_uri(uri)
                        if path:
                            roots = [path.parent.resolve()]
                else:
                    if uri not in docs:
                        continue
                    if version <= versions.get(uri, -1):
                        continue
                    current = docs[uri]
                    for change in params.get("contentChanges", []):
                        if "range" not in change:
                            current = change["text"]
                            continue
                        r = change["range"]
                        start, end = _offset(current, r["start"]), _offset(current, r["end"])
                        if start > end:
                            raise ValueError("reversed edit range")
                        if "rangeLength" in change and _units(current[start:end]) != change["rangeLength"]:
                            raise ValueError("edit rangeLength disagrees with document")
                        current = current[:start] + change["text"] + current[end:]
                    docs[uri] = current
                versions[uri] = version
                _send({"jsonrpc": "2.0", "method": "textDocument/publishDiagnostics",
                       "params": {"uri": uri, "version": version, "diagnostics": _document_diagnostics(uri, docs[uri])}})
            elif method == "textDocument/didClose":
                uri = params["textDocument"]["uri"]
                docs.pop(uri, None)
                versions.pop(uri, None)
                _send({"jsonrpc": "2.0", "method": "textDocument/publishDiagnostics",
                       "params": {"uri": uri, "diagnostics": []}})
            elif method.startswith("textDocument/"):
                uri = params["textDocument"]["uri"]
                pos = params.get("position", {})
                if not isinstance(uri, str) or not isinstance(pos, dict):
                    raise ValueError("textDocument.uri must be text and position must be an object")
                texts = _workspace_texts(roots, docs) if method in (
                    "textDocument/hover", "textDocument/definition", "textDocument/references", "textDocument/rename") else docs
                text = texts.get(uri, "")
                word = _word_at(text, pos.get("line", 0), pos.get("character", 0))
                if method == "textDocument/hover":
                    description = KEYWORDS.get(word)
                    loc, _ = _resolve_workspace_symbol(texts, uri, word, pos)
                    if description or loc:
                        result = {"contents": {"kind": "plaintext", "value": description or ("Sovren symbol: " + word)}}
                elif method == "textDocument/definition":
                    scope, problem = _resolve_workspace_symbol(texts, uri, word, pos)
                    if scope:
                        result = ({"uri": scope["uri"], "range": scope["definition"]}
                                  if scope["kind"] == "local" else
                                  {"uri": scope["declarations"][0]["uri"],
                                   "range": scope["declarations"][0]["range"]})
                elif method == "textDocument/formatting":
                    formatted = _fmt_text(text)
                    result = [] if formatted == text else [{"range": {"start": {"line": 0, "character": 0},
                               "end": _end(text)}, "newText": formatted}]
                elif method == "textDocument/documentSymbol":
                    result = _declarations(text)
                elif method == "textDocument/references":
                    scope, problem = _resolve_workspace_symbol(texts, uri, word, pos)
                    if problem and mid is not None:
                        error = (-32602, problem)
                    elif scope:
                        context = params.get("context") or {}
                        result = _symbol_references(texts, word, scope,
                                                    bool(context.get("includeDeclaration", False)))
                elif method == "textDocument/rename":
                    new_name = params.get("newName", "")
                    if not isinstance(new_name, str) or not re.fullmatch(r"[A-Za-z_]\w*", new_name):
                        error = (-32602, "newName must be one Sovren identifier")
                    elif new_name in KEYWORDS or new_name in {"else", "true", "false", "enum", "task"}:
                        error = (-32602, "newName is a reserved keyword")
                    else:
                        scope, problem = _resolve_workspace_symbol(texts, uri, word, pos)
                        if problem:
                            error = (-32602, problem)
                        else:
                            if new_name != word:
                                collision = _global_declarations(texts, new_name)
                                for check_uri, check_text in texts.items():
                                    _, tasks = _function_ranges(check_text)
                                    for task in tasks:
                                        if scope["kind"] == "global" or (check_uri == uri and task["start"] == scope["start"]):
                                            collision += [task] if new_name in task["params"] or new_name in task["locals"] else []
                                if collision:
                                    raise ValueError("rename would collide with an existing symbol")
                            refs = _symbol_references(texts, word, scope, True)
                            changes = {}
                            for ref in refs:
                                changes.setdefault(ref["uri"], []).append(
                                    {"range": ref["range"], "newText": new_name})
                            result = {"changes": changes}
                elif method == "textDocument/completion":
                    items = [{"label": k, "kind": 14, "detail": v} for k, v in KEYWORDS.items()]
                    items += [{"label": d["name"], "kind": 3} for d in _declarations(text)]
                    result = {"isIncomplete": False, "items": items}
                else:
                    error = (-32601, "method not found")
            elif method == "workspace/symbol":
                texts = _workspace_texts(roots, docs)
                result = _workspace_symbols(texts, str(params.get("query", "")))
            elif mid is not None:
                error = (-32601, "method not found")
        except (KeyError, TypeError, ValueError) as exc:
            error = (-32602, str(exc))
            if mid is None:
                _send({"jsonrpc": "2.0", "method": "window/logMessage",
                       "params": {"type": 1, "message": str(exc)}})
        if mid is not None:
            if error:
                _send({"jsonrpc": "2.0", "id": mid, "error": {"code": error[0], "message": error[1]}})
            else:
                _send({"jsonrpc": "2.0", "id": mid, "result": result})

def project():
    cwd = Path.cwd().resolve()
    for base in (cwd, *cwd.parents):
        manifest = base / "sovren.json"
        if manifest.is_file():
            data = json.loads(manifest.read_text(encoding="utf-8"))
            if data.get("schema") != 1:
                raise ValueError("unsupported sovren.json schema")
            source = data.get("source", "src/main.sov")
            if not isinstance(source, str) or Path(source).is_absolute() or ".." in Path(source).parts:
                raise ValueError("project source must be a relative path within the project")
            resolved = (base / source).resolve()
            if not resolved.is_relative_to(base):
                raise ValueError("project source escapes project directory")
            return base, data, resolved
    raise ValueError("no source argument or sovren.json project found")

def cmd_new(path, existing=False):
    base = Path(path).resolve()
    if base.exists() and not existing:
        raise ValueError("project directory already exists")
    base.mkdir(parents=True, exist_ok=existing)
    main = base / "src/main.sov"
    manifest = base / "sovren.json"
    for p in (main, manifest):
        if p.exists() or p.is_symlink():
            raise ValueError("refusing to replace " + str(p))
    main.parent.mkdir(exist_ok=True)
    main.write_text("main:\n    print 'Hello, Sovren!'\n    return 0\n", encoding="utf-8")
    manifest.write_text(json.dumps({"schema": 1, "name": base.name, "source": "src/main.sov"}, indent=2) + "\n", encoding="utf-8")
    print("Created Sovren project: " + str(base))
    return 0

def _https(url):
    parsed = urlparse(url)
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password or parsed.fragment:
        raise ValueError("distribution URL must use HTTPS without credentials or fragments")

class _SecureRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, request, fp, code, msg, headers, newurl):
        _https(newurl)
        return super().redirect_request(request, fp, code, msg, headers, newurl)

def cmd_upgrade(url, digest, prefix, check=False, bundle=None):
    if os.environ.get("SOVREN_NO_UPDATE") == "1":
        print("sovren: updates disabled by SOVREN_NO_UPDATE=1")
        return 0
    if (not url and not bundle) or not digest:
        raise ValueError("an update URL and archive SHA-256 are required; the CLI defaults to the v0.1.0 GitHub release asset URL")
    if bundle is None:
        _https(url)
    if not re.fullmatch(r"[a-fA-F0-9]{64}", digest):
        raise ValueError("distribution SHA-256 must contain exactly 64 hex digits")
    # The archive digest is an out-of-band trust anchor. No remote installer
    # code is executed; the locally installed, pinned installer verifies files.
    with tempfile.TemporaryDirectory(prefix="sov-upgrade-") as temporary:
        work = Path(temporary)
        archive = work / "distribution.zip"
        if bundle is not None:
            response_context = Path(bundle).open("rb")
        else:
            request = urllib.request.Request(url, headers={"User-Agent": "sovren-upgrade/1"})
            opener = urllib.request.build_opener(_SecureRedirect())
            response_context = opener.open(request, timeout=15)
        with response_context as response, archive.open("wb") as out:
            if bundle is None:
                _https(response.geturl())
            size, hasher = 0, hashlib.sha256()
            while True:
                chunk = response.read(65536)
                if not chunk:
                    break
                size += len(chunk)
                if size > 64 * 1024 * 1024:
                    raise ValueError("distribution archive exceeds 64 MiB")
                hasher.update(chunk)
                out.write(chunk)
        if hasher.hexdigest() != digest.lower():
            raise ValueError("distribution archive SHA-256 mismatch")
        package = work / "package"
        package.mkdir()
        with zipfile.ZipFile(archive) as zf:
            entries = zf.infolist()
            if len(entries) > 8192 or sum(i.file_size for i in entries) > 64 * 1024 * 1024:
                raise ValueError("expanded distribution exceeds limits")
            names = set()
            for item in entries:
                p = PurePosixPath(item.filename)
                mode = (item.external_attr >> 16) & 0o170000
                if (p.is_absolute() or ".." in p.parts or not p.parts or
                    "\\" in item.filename or ":" in item.filename or
                    mode not in (0, 0o100000, 0o040000) or
                    item.filename in names):
                    raise ValueError("unsafe or duplicate distribution entry: " + item.filename)
                names.add(item.filename)
                dest = package.joinpath(*p.parts)
                if item.is_dir():
                    dest.mkdir(parents=True, exist_ok=True)
                else:
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    with zf.open(item) as src, dest.open("xb") as out:
                        while True:
                            chunk = src.read(65536)
                            if not chunk:
                                break
                            out.write(chunk)
        from sov_install import install, validate
        count, profile = validate(package)
        if check:
            print("Verified distribution: " + profile + ", " + str(count) + " pinned sources")
            return 0
        bindir, count, profile = install(Path(prefix), root=package)
    print("Upgraded " + profile + " with " + str(count) + " pinned sources: " + str(bindir))
    return 0

def _test_spec(source):
    sidecar = source.with_suffix('.test.json')
    spec = json.loads(sidecar.read_text(encoding='utf-8')) if sidecar.is_file() else {}
    if not isinstance(spec, dict) or set(spec) - {'schema', 'args', 'stdin', 'files', 'assertions', 'compile_exit', 'allow_fs'}:
        raise ValueError(str(sidecar) + ': unknown fixture fields')
    if spec.get('schema', 1) != 1:
        raise ValueError('unsupported test fixture schema')
    if not isinstance(spec.get('args', []), list) or any(not isinstance(x, str) for x in spec.get('args', [])):
        raise ValueError('fixture args must be strings')
    if not isinstance(spec.get('stdin', ''), str) or not isinstance(spec.get('allow_fs', False), bool):
        raise ValueError('invalid fixture stdin/allow_fs')
    if type(spec.get('compile_exit', 0)) is not int:
        raise ValueError('fixture compile_exit must be an integer')
    files = spec.get('files', {})
    if not isinstance(files, dict):
        raise ValueError('fixture files must map relative paths to text')
    for name, value in files.items():
        path = PurePosixPath(name)
        if not name or path.is_absolute() or '..' in path.parts or '\\' in name or ':' in name or not isinstance(value, str):
            raise ValueError('invalid fixture file path/content')
    assertions = spec.get('assertions', [])
    if not isinstance(assertions, list):
        raise ValueError('fixture assertions must be a list')
    for item in assertions:
        if (not isinstance(item, dict) or set(item) - {'phase', 'stream', 'equals', 'contains'} or
            item.get('phase', 'run') not in ('compile', 'run') or
            item.get('stream') not in ('stdout', 'stderr', 'exit') or
            ('equals' in item) == ('contains' in item)):
            raise ValueError('invalid structured assertion')
        expected = item.get('equals', item.get('contains'))
        if item['stream'] == 'exit':
            if type(expected) is not int or 'contains' in item:
                raise ValueError('exit assertion requires integer equals')
        elif not isinstance(expected, str):
            raise ValueError('stream assertion requires text')
        if spec.get('compile_exit', 0) != 0 and item.get('phase', 'run') == 'run':
            raise ValueError('compile rejection fixture cannot assert runtime output')
    return spec

def _test_process(command, cwd, timeout, data, env):
    """Bound child time/output and reap its process group on timeout."""
    import signal
    def limits():
        import resource
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
        resource.setrlimit(resource.RLIMIT_FSIZE, (1024 * 1024, 1024 * 1024))
    with tempfile.TemporaryFile() as stdout, tempfile.TemporaryFile() as stderr:
        process = subprocess.Popen(command, cwd=cwd, env=env, stdin=subprocess.PIPE,
                stdout=stdout, stderr=stderr, start_new_session=os.name != 'nt',
                preexec_fn=limits if os.name != 'nt' else None)
        timed_out = False
        try:
            process.communicate(data.encode('utf-8'), timeout=timeout)
        except subprocess.TimeoutExpired:
            timed_out = True
            if os.name == 'nt':
                process.kill()
            else:
                os.killpg(process.pid, signal.SIGKILL)
            process.communicate()
        stdout.seek(0); stderr.seek(0)
        out, err = stdout.read(1024 * 1024 + 1), stderr.read(1024 * 1024 + 1)
        return {'exit': process.returncode, 'stdout': out.decode('utf-8', errors='replace'),
                'stderr': err.decode('utf-8', errors='replace'), 'timed_out': timed_out,
                'output_limit': len(out) >= 1024 * 1024 or len(err) >= 1024 * 1024}

def cmd_test(path, compiler, runner=(), report=None, timeout=10):
    import math
    if not math.isfinite(timeout) or not 0 < timeout <= 60:
        raise ValueError('test timeout must be greater than zero and at most 60 seconds')
    path = Path(path).resolve() if not Path(path).is_symlink() else Path(path)
    files = _sov_files(path)
    if path.is_dir():
        files = [p for p in files if p.name.startswith('test_') or p.name.endswith('_test.sov')]
    if not files:
        raise ValueError('no test files')
    specs = [(p.resolve(), _test_spec(p)) for p in files]
    rows = []
    for source, spec in specs:
        with tempfile.TemporaryDirectory(prefix='sov-test-') as temporary:
            work = Path(temporary)
            env = dict(os.environ, HOME=temporary, TMPDIR=temporary, TEMP=temporary, TMP=temporary,
                       PYTHONDONTWRITEBYTECODE='1', LC_ALL='C.UTF-8')
            image = work / ('image.exe' if os.name == 'nt' else 'image')
            phases = {'compile': _test_process([*compiler, str(source), '-o', str(image),
                    *(['--allow-fs'] if spec.get('allow_fs') else [])], ROOT, timeout, '', env)}
            checks = []
            def assertion(phase, stream, expected, contains=False):
                actual = phases.get(phase, {}).get(stream)
                passed = actual is not None and (expected in actual if contains else actual == expected)
                checks.append(dict(phase=phase, stream=stream, operation='contains' if contains else 'equals',
                                   expected=expected, actual=actual, passed=passed))
            expected_compile = spec.get('compile_exit', 0)
            assertion('compile', 'exit', expected_compile)
            if phases['compile']['exit'] == 0 and expected_compile == 0:
                for name, value in spec.get('files', {}).items():
                    dest = work.joinpath(*PurePosixPath(name).parts)
                    if dest == image:
                        raise ValueError('fixture cannot replace its compiled image')
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    dest.write_text(value, encoding='utf-8')
                phases['run'] = _test_process([*runner, str(image), *spec.get('args', [])],
                                              work, timeout, spec.get('stdin', ''), env)
                if not any(a.get('phase', 'run') == 'run' and a['stream'] == 'exit' for a in spec.get('assertions', [])):
                    assertion('run', 'exit', 0)
            for item in spec.get('assertions', []):
                assertion(item.get('phase', 'run'), item['stream'], item.get('equals', item.get('contains')), 'contains' in item)
            passed = all(c['passed'] for c in checks) and not any(p['timed_out'] or p['output_limit'] for p in phases.values())
            rows.append(dict(file=str(source), passed=passed, assertions=checks, phases=phases))
            print(('PASS ' if passed else 'FAIL ') + str(source))
            if not passed:
                print(json.dumps(rows[-1], ensure_ascii=False, indent=2))
    result = dict(schema=1, passed=all(r['passed'] for r in rows), tests=rows,
                  total=len(rows), passed_count=sum(r['passed'] for r in rows))
    if report:
        Path(report).write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('sov test: ' + str(result['passed_count']) + '/' + str(len(rows)) + ' passed')
    return 0 if result['passed'] else 1
