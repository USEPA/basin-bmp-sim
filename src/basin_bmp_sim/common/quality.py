"""Collect bounded, deterministic QA evidence independently of result retention."""
from contextlib import contextmanager
from contextvars import ContextVar
from copy import deepcopy

from basin_bmp_sim.common.json_io import canonical_json
from basin_bmp_sim.common.validation import finite, text

_CAPTURE = ContextVar("quality_capture", default=None)
_SEVERITY = {"INFO": 0, "PASS": 1, "WARNING": 2, "ERROR": 3}


def finding(code, status, message, *, value=None, unit=None, context=None):
    """Construct a portable finding, rejecting failed checks before publication.

    Parameters
    ----------
    code, status, message : str
        Stable check ID, severity and short description.
    value : float, optional
        Finite measurement for the current observation.
    unit : str, optional
        Measurement unit, consistent across observations of this check.
    context : dict, optional
        Small JSON object identifying an example or the affected population.

    Returns
    -------
    dict
        One validated finding. A hard error raises even outside a capture scope.
    """
    if not isinstance(status, str) or status not in _SEVERITY:
        raise ValueError(f"Unknown QA status {status!r}")
    entry = dict(code=text(code, "QA code"), status=status, message=text(message, "QA message"))
    if value is not None:
        entry["value"] = finite(value, code)
    if unit is not None:
        entry["unit"] = text(unit, "QA unit")
    if context is not None:
        if not isinstance(context, dict):
            raise ValueError("QA context must be a mapping")
        canonical_json(context)
        entry["context"] = deepcopy(context)
    if status == "ERROR":
        raise ValueError(f"{code}: {message} (value={value}, context={context})")
    return entry


@contextmanager
def capture():
    """Isolate one synchronous evaluation group, restoring outer observers on exit.

    Yields
    ------
    dict
        Mutable mapping from check ID to aggregate evidence for this scope.
    """
    state = {}
    token = _CAPTURE.set(state)
    try:
        yield state
    finally:
        _CAPTURE.reset(token)


def merge_checks(state, incoming):
    """Combine a worker's evidence with the transaction that owns its inventory.

    Parameters
    ----------
    state, incoming : dict
        Destination and new check aggregates. Merge in inventory order.
    """
    for code, item in incoming.items():
        if code not in state:
            state[code] = deepcopy(item)
            continue
        acc = state[code]
        if acc.get("identity") != item.get("identity"):
            raise ValueError(f"{code}: expected identical values within this study stream")
        if acc.get("unit") != item.get("unit") or ("sum" in acc) != ("sum" in item):
            raise ValueError(f"Inconsistent QA measurement for {code}")
        acc["count"] += item["count"]
        for status, count in item["counts"].items():
            acc["counts"][status] = acc["counts"].get(status, 0) + count
        if _SEVERITY[item["status"]] > _SEVERITY[acc["status"]]:
            acc.update(status=item["status"], message=item["message"])
            acc.pop("context", None)
            if "context" in item:
                acc["context"] = deepcopy(item["context"])
        if "sum" in item:
            acc["minimum"] = min(acc["minimum"], item["minimum"])
            acc["maximum"] = max(acc["maximum"], item["maximum"])
            acc["sum"] = finite(acc["sum"] + item["sum"], code)


def check_identity(code, identity, message):
    """Verify a promised shared model state across calls and worker checkpoints.

    Parameters
    ----------
    code, identity, message : str
        Stable key, fingerprint of the values and description.
    """
    if _CAPTURE.get() is not None:
        row = finding(code, "PASS", message)
        row.update(count=1, counts={"PASS": 1}, identity=text(identity, "shared state identity"))
        merge_checks(_CAPTURE.get(), {code: row})


def collecting():
    """Check whether an evaluation has an active QA accumulator.

    Returns
    -------
    bool
        True when evidence will be collected.
    """
    return _CAPTURE.get() is not None


def check(code, status, message, *, value=None, unit=None, context=None):
    """Record one model check without retaining per-placement diagnostic tables.

    Parameters
    ----------
    code, status, message : str
        Check ID, PASS, WARNING, INFO or ERROR, and concise explanation.
    value : float, optional
        Numeric observation. Aggregates retain count, sum and extremes.
    unit : str, optional
        Physical units.
    context : dict, optional
        First example at the highest severity, kept per check.
    """
    state = _CAPTURE.get()
    if state is None and status in ("PASS", "INFO", "WARNING"):
        if value is not None:
            finite(value, code)
        return
    # Copy and serialize example metadata only when it can enter the report.
    old = state.get(code) if state is not None else None
    if old is not None and _SEVERITY.get(status, 3) <= _SEVERITY[old["status"]]:
        context = None
    entry = finding(code, status, message, value=value, unit=unit, context=context)
    entry.update(count=1, counts={status: 1})
    if value is not None:
        entry["sum"] = entry["minimum"] = entry["maximum"] = entry.pop("value")
    merge_checks(state, {code: entry})


def outcome(findings):
    """Summarize QA without treating missing evidence as a pass.

    Parameters
    ----------
    findings : iterable of dict
        Individual or aggregated findings.

    Returns
    -------
    str
        Worst observed severity, or INFO for no observations.
    """
    status = max((row["status"] for row in findings), key=_SEVERITY.__getitem__, default="INFO")
    if status == "ERROR":
        raise ValueError("Failed QA check prevents publication")
    return status
