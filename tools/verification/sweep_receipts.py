"""Fail closed on incomplete child receipts and partial release sweeps."""

import json
import re
import stat
from pathlib import Path


NONCE_ENV = "SOVREN_VERIFICATION_SESSION"
SHA = re.compile(r"[0-9a-f]{64}\Z")
MAX_RECEIPT_BYTES = 128 << 20


def digest(value):
    return isinstance(value, str) and SHA.fullmatch(value) is not None


def read_receipt(path):
    try:
        meta = path.lstat()
        if not stat.S_ISREG(meta.st_mode) or not 0 < meta.st_size <= MAX_RECEIPT_BYTES:
            return None, "receipt is not a bounded regular file", None
        data = path.read_bytes()
    except OSError as err:
        return None, f"missing receipt ({type(err).__name__})", None
    try:
        obj = json.loads(data)
    except (ValueError, RecursionError) as err:
        return None, f"invalid receipt ({type(err).__name__})", data
    if isinstance(obj, dict) and obj:
        return obj, None, data
    return None, "receipt must be a nonempty JSON object", data


def nonempty_rows(value):
    return isinstance(value, list) and bool(value) and all(isinstance(row, dict) and row for row in value)


def counted(payload, *, strict):
    rows = payload.get("rows")
    if not nonempty_rows(rows) or type(payload.get("total")) is not int or payload["total"] != len(rows):
        return False
    if any(type(row.get("passed")) is not bool for row in rows):
        return False
    count = sum(row["passed"] for row in rows)
    if strict and (type(payload.get("passed")) is not int or payload["passed"] != count):
        return False
    return count == len(rows)


def explicit_compiler_matches(payload, check, initial, root):
    if "compiler_sha256" not in payload:
        return True
    current = payload["compiler_sha256"]
    if not digest(current):
        return False
    command = check["command"]
    if "--compiler" not in command:
        return True  # Other validators own per-lane derives not selected by this option.
    path = Path(command[command.index("--compiler") + 1])
    if path.is_absolute():
        try:
            path = path.relative_to(root)
        except ValueError:
            return True  # Derivation outside the checkout is not a release input pin.
    key = path.as_posix()
    return key not in initial or initial[key] == current


def receipt_error(payload, check, initial, session, root):
    """Validate the evidence protocol; exit status and owner oracles are also required."""
    cid = check["id"]
    if not isinstance(payload, dict) or not payload:
        return "missing or empty JSON receipt"
    if not explicit_compiler_matches(payload, check, initial, root):
        return "compiler identity disagrees with the lane's pinned compiler"
    if "rows" in payload and not nonempty_rows(payload["rows"]):
        return "empty or malformed result population"
    if "pass_all" in payload and payload["pass_all"] is not True:
        return "owner gate reports a failed population"
    if payload.get("input_drift") is True:
        return "owner gate reports input drift"
    if check.get("fleet"):
        rows = payload.get("rows", [])
        if len(rows) == 1 and rows[0].get("id") == cid.removeprefix("fleet-"):
            row = rows[0]
            if (payload.get("session_nonce") == session and payload.get("pass_all") is True
                    and row.get("emit") == "yes" and type(row.get("compile_rc")) is int and row["compile_rc"] == 0
                    and type(row.get("image_bytes")) is int and row["image_bytes"] > 0
                    and digest(row.get("image_sha256")) and digest(payload.get("fixture_sha256"))
                    and initial.get(payload.get("fixture")) == payload.get("fixture_sha256")
                    and digest(row.get("driver_sha256"))
                    and initial.get(row.get("driver")) == row.get("driver_sha256")):
                return None
        return "fleet emit receipt does not match the current target, fixture, or driver"
    if payload.get("session_nonce") is not None or "execution_scope" in payload and "kind" in payload:
        if payload.get("session_nonce") != session:
            return "receipt does not belong to the current verification session"
        if payload.get("input_sha256") != initial or payload.get("input_drift") is not False:
            return "receipt inputs do not match the current sweep"
        if (type(payload.get("schema")) is not int or payload["schema"] != 1
                or payload.get("pass_all") is not True or not counted(payload, strict=True)):
            return "receipt population or success predicates are invalid"
        return None

    # Legacy gate exceptions are explicit. A generic JSON object or a single
    # Boolean can never be accepted in place of an owner gate's result.
    if cid.startswith("corpus-82-"):
        inputs = payload.get("input_sha256")
        if (isinstance(inputs, dict) and inputs and all(initial.get(k) == v for k, v in inputs.items() if k in initial)
                and initial.get("compilers/linux/compiler") == payload.get("compiler_sha256")
                and payload.get("pass_all") is True
                and counted(payload, strict=True) and digest(payload.get("compiler_sha256"))):
            return None
    elif cid.startswith("security-runtime-"):
        checks = payload.get("checks")
        if (payload.get("passed") is True and nonempty_rows(checks)
                and all(row.get("passed") is not False for row in checks)
                and digest(payload.get("compiler_sha256"))):
            return None
    elif cid.startswith("scale-phase3-"):
        if (payload.get("pass_all_selected") is True and nonempty_rows(payload.get("cases"))
                and all(row.get("status") == "pass" for row in payload["cases"])
                and digest(payload.get("compiler_sha256"))):
            return None
    elif cid.startswith("goose-") and not cid.startswith("goose-arm64-"):
        if (nonempty_rows(payload.get("rows")) and all(x.get("verified") is True for x in payload["rows"])
                and isinstance(payload.get("summary"), dict) and payload["summary"].get("verified") is True
                and digest(payload.get("compiler_sha256"))):
            return None
    elif cid.startswith("output-failure-paths"):
        if (payload.get("pass_all") is True and nonempty_rows(payload.get("results"))
                and all(row.get("pass_test") is True for row in payload["results"])
                and digest(payload.get("compiler_sha256"))):
            return None
    elif cid.startswith("tooling-"):
        if (nonempty_rows(payload.get("rows")) and all(row.get("passed") is True for row in payload["rows"])
                and digest(payload.get("compiler_sha256"))):
            return None
    elif cid == "fast-p5_scaling":
        if (payload.get("passed") is True and payload.get("correctness_pass") is True
                and nonempty_rows(payload.get("rows")) and digest(payload.get("compiler_sha256"))):
            return None
    elif cid == "fast-path_independent":
        if (payload.get("status") == "PASS" and nonempty_rows(payload.get("targets"))
                and digest(payload.get("source_sha256"))):
            return None
    elif cid == "backend-core":
        if payload.get("fixed_point") is True and digest(payload.get("compiler_sha256")):
            return None
    elif cid == "backend-arm":
        if digest(payload.get("driver_sha256")) and isinstance(payload.get("image"), dict) and payload["image"]:
            return None
    elif cid == "backend-bridge-abi":
        if payload.get("kernel_argument_registers_preserved") is True and payload.get("seven_arguments"):
            return None
    elif cid == "backend-shared":
        if nonempty_rows(payload.get("rows")):
            return None
    return "receipt fails the required owner schema or success predicates"


def complete(required, rows, drift):
    ids = [row["id"] for row in rows]
    return bool(required) and not drift and ids == required and len(set(ids)) == len(ids)


def require_current_samples(data, before, session):
    if (not isinstance(data, dict) or not session or data.get("session_nonce") != session
            or data.get("input_sha256") != before or data.get("same_sweep") is not True):
        raise ValueError("sample aggregation requires the current verification session and matching inputs")
    checks = data.get("checks")
    if not isinstance(checks, dict) or not checks:
        raise ValueError("sample receipt has no measurements")
    return checks
