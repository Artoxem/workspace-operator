"""Make README.md safe for PyPI long descriptions.

PyPI does not resolve relative URLs against the repository: docs/AUTH_SETUP.md
would become a link to pypi.org/.../AUTH_SETUP.md. The release workflow runs
this script before python -m build; the change lives only in the runner, so the
committed README keeps its relative links for GitHub.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
README = ROOT / "README.md"
REPO = "Artoxem/workspace-operator"
RAW_BASE = "https://raw.githubusercontent.com/" + REPO + "/master/"
BLOB_BASE = "https://github.com/" + REPO + "/blob/master/"

# One optional nesting level so a badge like [![img](abs)](rel) still matches.
TARGET = re.compile(r"(!?)\[((?:[^\[\]]|\[[^\[\]]*\])*)\]\(([^)\s]+)\)")


def absolutize(text: str) -> str:
    """Rewrite relative Markdown links and images to absolute GitHub URLs."""

    def fix(match: "re.Match[str]") -> str:
        marker, label, target = match.group(1), match.group(2), match.group(3)
        if target.startswith(("http://", "https://", "mailto:", "#")):
            return match.group(0)
        base = RAW_BASE if marker else BLOB_BASE
        return marker + "[" + label + "](" + base + target + ")"

    return TARGET.sub(fix, text)


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    text = README.read_text(encoding="utf-8")
    fixed = absolutize(text)
    if "--check" in argv:
        if fixed != text:
            print("README.md still has relative links; PyPI would break them")
            return 1
        print("README.md is PyPI-friendly")
        return 0
    if fixed == text:
        print("README.md is already PyPI-friendly")
        return 0
    README.write_text(fixed, encoding="utf-8", newline="")
    print("Rewrote relative README links to absolute GitHub URLs")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
