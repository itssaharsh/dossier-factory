from __future__ import annotations


def run_build(domain, *, budget=80, deadline_s=280.0, cancelled=lambda: False):
    from . import BuildResult

    return BuildResult()
