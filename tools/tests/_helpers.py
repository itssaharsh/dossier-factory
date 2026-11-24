import os
import subprocess
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
ROOM = os.path.join(HERE, "fixtures", "room.json")


def make_repo(parent: str) -> str:
    """Synthetic repo matching the room fixture: three commits by seats."""
    repo = os.path.join(parent, "repo")
    os.makedirs(repo)
    run = lambda *a, **e: subprocess.run(a, cwd=repo, check=True, capture_output=True,
                                         env={**os.environ, **e})
    run("git", "init", "-q")
    for i, (who, when, subj) in enumerate([("planner", "10:05:00", "plan"),
                                           ("builder", "10:20:00", "fix after review stage-1"),
                                           ("builder", "11:10:00", "stage-2: add thing")]):
        with open(os.path.join(repo, f"f{i}.txt"), "w") as fh:
            fh.write("a\nb\n" * (i + 1))
        stamp = f"2026-01-01T{when}+00:00"
        run("git", "add", ".")
        run("git", "-c", "user.email=x@example.invalid", "commit", "-q", "-m", subj,
            GIT_AUTHOR_NAME=who, GIT_AUTHOR_DATE=stamp, GIT_COMMITTER_NAME=who,
            GIT_COMMITTER_DATE=stamp)
    return repo
