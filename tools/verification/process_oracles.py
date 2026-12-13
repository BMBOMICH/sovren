"""Exact process-output oracles shared by native and kernel-guest gates."""

def quiet_trap(execution, allowed_statuses):
    """Accept only a declared trap status and completely empty output streams."""
    return bool(execution is not None
                and type(execution.get("rc")) is int
                and execution["rc"] in allowed_statuses
                and execution.get("stdout") == ""
                and execution.get("stderr") == "")
