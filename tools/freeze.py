#!/usr/bin/env python3
"""Freeze a folder of the shared repository at a revision: from then on the repository refuses any push
that changes it.

usage: freeze.py <folder> <full revision>      run from a clone whose origin is the shared repository
"""
import pathlib
import subprocess
import sys


def git(*args, cwd=None):
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True)


def main() -> int:
    if len(sys.argv) != 3 or len(sys.argv[2]) != 40:
        sys.exit(__doc__)
    folder, rev = sys.argv[1].strip("/"), sys.argv[2]
    origin = pathlib.Path(git("remote", "get-url", "origin").stdout.strip())
    if not (origin / ".git" / "frozen").is_dir():
        sys.exit(f"{origin} has no freeze support")
    git("fetch", "-q", "origin")
    if git("merge-base", "--is-ancestor", rev, "origin/main").returncode:
        sys.exit(f"{rev} is not on origin/main")
    if git("diff", "--quiet", rev, "origin/main", "--", folder).returncode:
        sys.exit(f"{folder} changed on origin/main after {rev}; settle that before freezing")
    (origin / ".git" / "frozen" / folder).write_text(rev + "\n")
    print(f"{folder} frozen at {rev}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
