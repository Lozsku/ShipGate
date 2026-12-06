"""Tiny pytest plugin that writes one outcome per test node id.

Loaded with ``-p tf_report`` (its directory must be on PYTHONPATH). Uses only
pytest hooks, so the task image needs no extra packages. The output path comes
from the TF_REPORT environment variable.
"""

from __future__ import annotations

import json
import os

_RANK = {"passed": 0, "skipped": 1, "xfailed": 1, "failed": 2, "error": 3}
_results: dict[str, str] = {}


def _set(nodeid: str, outcome: str) -> None:
    old = _results.get(nodeid)
    if old is None or _RANK[outcome] > _RANK[old]:
        _results[nodeid] = outcome


def pytest_runtest_logreport(report):  # type: ignore[no-untyped-def]
    if report.when == "call":
        if hasattr(report, "wasxfail"):
            _set(report.nodeid, "xfailed")
        else:
            _set(report.nodeid, report.outcome)
    elif report.failed:
        _set(report.nodeid, "error")
    elif report.skipped:
        _set(report.nodeid, "skipped")


def pytest_collectreport(report):  # type: ignore[no-untyped-def]
    # A module that fails to import still has to show up, otherwise its tests
    # would silently vanish from the results.
    if report.failed:
        _set(f"{report.nodeid}::<collection>", "error")


def pytest_sessionfinish(session, exitstatus):  # type: ignore[no-untyped-def]
    path = os.environ.get("TF_REPORT")
    if path:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(_results, f, indent=0, sort_keys=True)
