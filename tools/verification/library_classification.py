"""Reviewed host-provider requirements; classification never implies API execution."""
INTEGRATIONS = {
    "checked_integer": ("compiler integration", "transpiler preamble requires its compiler-owned tp_* state", ("tp_emit", "tp_js", "tp_ts")),
    "constant_eval": ("compiler integration", "shared compiler include requires cval and the host parser helpers", ("cval", "ceval", "digitb")),
    "driver_compat": ("compiler integration", "shared driver profiling adapter requires host argument parser acx_has", ("acx_has",)),
}
for letter in "abcdefghijklmn":
    INTEGRATIONS["ktest_"+letter] = ("kernel test integration", "privileged serial I/O requires a kernel port-I/O provider", ("port_",))
INTEGRATIONS["ktiny"] = ("kernel test integration", "privileged serial I/O requires a kernel port-I/O provider", ("port_out8",))
for name in ("sovnet_abi", "sovproc_abi", "sovprocess_abi", "sovservice_abi", "sovstorage_abi", "sovsys_abi", "sovsys_kernel_abi", "sovsyslog_abi"):
    INTEGRATIONS[name] = ("SovrenOS ABI integration", "generated ABI bindings require the SovrenOS syscall/kernel provider", ("sovrenos/abi/syscalls.sov", "SOVSYS_"))

def classification(module, closure_text):
    item = INTEGRATIONS.get(module)
    if item is None:
        return None
    category, reason, required = item
    return dict(category=category, reason=reason, valid=all(token in closure_text for token in required),
                required_host_markers=list(required), api_execution_verified=False)
