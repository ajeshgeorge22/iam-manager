"""Embed docs/diagrams/*.mmd into the Markdown docs.

The .mmd files are the editable source. A doc includes one with:

    <!-- diagram: 01-system-context -->
    <!-- /diagram -->

Usage:
    python scripts/sync_diagrams.py          # rewrite the docs
    python scripts/sync_diagrams.py --check  # exit 1 if any doc is out of date
"""

import re
import sys
from pathlib import Path

DOCS = Path(__file__).resolve().parent.parent / "docs"
BLOCK = re.compile(r"<!-- diagram: ([\w-]+) -->\n.*?<!-- /diagram -->", re.DOTALL)


def main() -> int:
    check = "--check" in sys.argv[1:]
    sources = {p.stem: p.read_text(encoding="utf-8").strip() for p in (DOCS / "diagrams").glob("*.mmd")}
    used: set[str] = set()
    stale: list[str] = []

    def embed(match: re.Match[str]) -> str:
        name = match.group(1)
        if name not in sources:
            raise SystemExit(f"unknown diagram: {name}")
        used.add(name)
        return f"<!-- diagram: {name} -->\n```mermaid\n{sources[name]}\n```\n<!-- /diagram -->"

    for doc in sorted(DOCS.rglob("*.md")):
        old = doc.read_text(encoding="utf-8")
        new = BLOCK.sub(embed, old)
        if new != old:
            stale.append(doc.relative_to(DOCS).as_posix())
            if not check:
                doc.write_text(new, encoding="utf-8", newline="\n")

    unused = sorted(set(sources) - used)
    if unused:
        print("not embedded in any doc:", ", ".join(unused))
    if stale:
        print("out of date:" if check else "updated:", ", ".join(stale))
    return 1 if unused or (check and stale) else 0


if __name__ == "__main__":
    sys.exit(main())
