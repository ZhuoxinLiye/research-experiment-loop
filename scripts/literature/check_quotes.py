#!/usr/bin/env python3
"""Check that every anchored quote in a claim card or ledger occurs in the full text.

A quote is written as an anchor in square brackets followed (within 40
characters, no line break, table cell boundary or other anchor in between) by
English text in curly quotes, e.g.

    原句 [S3.p2.1]：“standardizing the features removes the scale difference between dimensions”

Curly quotes inside the quoted text are matched as nested pairs. Quoted text
containing Chinese characters is treated as emphasis, not as an original quote,
and is not checked.

The anchor must be one written by ``fetch_paper.py`` into ``fulltext.md``.
Matching ignores case, whitespace and quote/dash variants; an ellipsis (… or ...)
splits a quote into fragments that must occur in order. Exit status 1 when any
quote is missing or sits under a different anchor.

Usage:
  python3 scripts/literature/check_quotes.py <card.md> <fulltext.md> [<fulltext.md> ...]
  (several full texts when one card quotes several papers; the anchor is looked up
   in each, and a quote counts as found if one full text contains it at that anchor)
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ANCHOR_LINE = re.compile(r"^\[([^\]\s]+)\]\s?(.*)$")
HEADING_LINE = re.compile(r"^#{2,6}\s+\[([^\]\s]+)\]\s?(.*)$")
# anchors written by fetch_paper.py: sections/appendices, abstract, references, PDF blocks, algorithms
ANCHOR_LIKE = re.compile(r"^(S\d|A\d|abs|bib\.|p\d+(\.\d+)?$|alg\d|uncovered)")
ANCHOR = re.compile(r"\[([A-Za-z0-9_.#\-]+)\]")
CJK = re.compile(r"[\u3000-\u303f\u4e00-\u9fff\uff00-\uffef]")
TRANSLATE = str.maketrans({"‘": "'", "’": "'", "“": '"', "”": '"', "–": "-", "—": "-", "−": "-", " ": " "})


def norm(text: str) -> str:
    return re.sub(r"\s+", "", text.translate(TRANSLATE).casefold())


def load(path: Path) -> dict[str, str]:
    blocks: dict[str, str] = {}
    current = None
    for line in path.read_text(encoding="utf-8").splitlines():
        match = ANCHOR_LINE.match(line) or HEADING_LINE.match(line)
        if match:
            current = match.group(1)
            blocks[current] = match.group(2)
        elif current and line.startswith("    |"):
            blocks[current] += " " + line.strip()
        elif not line.strip() or line.startswith("#"):
            current = None
        if HEADING_LINE.match(line):
            current = None  # a heading is its own block; following lines carry their own anchors
    return {key: norm(value) for key, value in blocks.items()}


def contains(haystack: str, quote: str) -> bool:
    pos = 0
    for fragment in re.split(r"…|\.\.\.", quote):
        fragment = norm(fragment)
        if not fragment:
            continue
        pos = haystack.find(fragment, pos)
        if pos < 0:
            return False
        pos += len(fragment)
    return True


def find_quotes(text: str) -> list[tuple[str, str]]:
    found = []
    for match in ANCHOR.finditer(text):
        j = match.end()
        while j < len(text) and j - match.end() <= 40 and text[j] not in "\n[|“":
            j += 1
        if j >= len(text) or text[j] != "“":
            continue
        depth, k = 0, j
        while k < len(text) and text[k] != "\n":
            if text[k] == "“":
                depth += 1
            elif text[k] == "”":
                depth -= 1
                if depth == 0:
                    break
            k += 1
        quote = text[j + 1:k]
        if depth != 0 or not quote.strip() or CJK.search(quote):
            continue
        found.append((match.group(1), quote))
    return found


def main() -> int:
    if len(sys.argv) < 3:
        print(__doc__)
        return 2
    card = Path(sys.argv[1]).read_text(encoding="utf-8")
    texts = [(Path(p), load(Path(p))) for p in sys.argv[2:]]
    quotes = find_quotes(card)
    bad = 0
    for anchor, quote in quotes:
        at_anchor = [p for p, blocks in texts if anchor in blocks and contains(blocks[anchor], quote)]
        if at_anchor:
            continue
        elsewhere = [f"{p.parent.name}:{key}" for p, blocks in texts for key, value in blocks.items()
                     if contains(value, quote)]
        bad += 1
        short = quote if len(quote) <= 90 else quote[:87] + "..."
        if elsewhere:
            print(f"WRONG ANCHOR [{anchor}] “{short}” -> found at {', '.join(elsewhere[:5])}")
        else:
            print(f"NOT FOUND   [{anchor}] “{short}”")
    known = set().union(*(blocks.keys() for _, blocks in texts))
    bare = sorted({m.group(1) for m in ANCHOR.finditer(card)
                   if ANCHOR_LIKE.match(m.group(1)) and m.group(1) not in known})
    for anchor in bare:
        bad += 1
        print(f"UNKNOWN ANCHOR [{anchor}] (not in the full text)")
    bound = {quote for _, quote in quotes}
    unbound = [q for q in re.findall(r"“([^“”\n]{20,})”", card) if not CJK.search(q) and q not in bound
               and not any(q in b for b in bound)]
    for q in unbound[:5]:
        print(f"UNBOUND     “{q[:80]}” (English quote without an anchor within 40 characters; not checked)")
    if len(unbound) > 5:
        print(f"UNBOUND     … {len(unbound) - 5} more")
    print(f"{len(quotes) - (bad - len(bare))}/{len(quotes)} quotes verified; "
          f"{len(bare)} unknown anchors; {len(unbound)} unbound English quotes")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
