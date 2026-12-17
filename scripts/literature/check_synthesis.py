#!/usr/bin/env python3
"""Check that a literature survey written for a change of research direction covers what the gate asks.

  python3 scripts/literature/check_synthesis.py docs/literature/syntheses/<date>-<name>.md [--max-age DAYS] [--min-papers N]

It checks the form of the survey, which is what a script can check:

  1. the search is on record: the "检索 / Search" line names what was searched and carries a date;
  2. the reading scope of the papers is stated;
  3. the section "对本方向的检验 / Tests of this direction" answers all five questions (closest
     precedent, results against the premise, simple baselines that are hard to beat, contradictions
     between published claims, premises taken for granted), each either with a link to a claim card
     that exists and was read beyond its abstract, or with "未找到 / not found" and the scope that
     was searched; and each row says what the finding means for the direction;
  4. enough was read to call it a survey: at least --min-papers claim cards (default 3, where the
     procedure starts) read beyond the abstract, counted over the whole survey;
  5. the quotes in every linked claim card still verify (check_quotes.py), for the cards whose full
     text is cached on this machine.

A claim card is a linked Markdown file in a `cards/` folder. The script cannot tell whether the
search was thorough or the reading careful: that stays with the reader of the survey. A search
older than --max-age days (default 90) is reported as a note. Exit status 1 when a check fails.
"""
from __future__ import annotations

import argparse
import datetime as dt
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[2]
# The five things a change of direction has to look for, and how a row names them. A row answers the
# first question whose words it carries, so "results against the premise" is not also read as the
# row about premises taken for granted.
QUESTIONS = {
    "results against the premise": ("不利", "against", "adverse", "contrary", "unfavo"),
    "closest precedent": ("先例", "precedent", "prior work", "closest"),
    "simple baselines": ("基线", "baseline"),
    "contradictions between published claims": ("矛盾", "分歧", "contradict", "conflict", "disagree"),
    "premises taken for granted": ("前提", "默认", "premise", "assum", "taken for granted"),
}
SECTION = re.compile(r"^(#{2,4})[ \t]+.*(?:本方向|方向的检验|this direction|the direction)", re.I | re.M)
NOT_FOUND = re.compile(r"未找到|not found|none found", re.I)
ABSTRACT_ONLY = re.compile(r"仅摘要|abstract only", re.I)
DATE = re.compile(r"\b(20\d{2})-(\d{2})-(\d{2})\b")
PLACEHOLDER = re.compile(r"<[^<>\n|]{2,}>")
LINK = re.compile(r"\]\(([^)\s]+)\)")
FENCE = re.compile(r"^```[^\n]*\n.*?^```[^\n]*$", re.M | re.S)


def header(text: str, names: tuple[str, ...]) -> str | None:
    """The value of a '- name：value' line near the top, whichever language it is in."""
    for line in text.splitlines()[:60]:
        match = re.match(r"^[-*][ \t]*(?:" + "|".join(names) + r")[ \t]*[：:][ \t]*(.*)$", line.strip(), re.I)
        if match:
            return match.group(1).strip()
    return None


def card_facts(card: Path) -> dict:
    """How much of the paper this card says was read, and where its full text is cached."""
    text = card.read_text(encoding="utf-8", errors="replace")
    scope = header(text, ("阅读范围", "read(?:ing)? scope")) or ""
    cache = header(text, ("全文缓存", "full[- ]text cache")) or ""
    chosen = scope.split("；")[0].split(";")[0].strip()
    options = sum(bool(re.search(word, chosen, re.I)) for word in (r"全文|full text", r"部分小节|sections?", r"仅摘要|abstract only"))
    if not chosen or PLACEHOLDER.search(chosen) or options != 1:
        depth = "unstated"  # the line is missing, or still lists the template's three options
    else:
        depth = "abstract" if ABSTRACT_ONLY.search(chosen) else "read"
    return {"depth": depth, "cache": cache.strip("`").strip()}


def card_links(text: str, base: Path) -> list[tuple[str, Path]]:
    """Links to claim cards: Markdown files in a cards/ folder, resolved from the survey's own folder."""
    found = []
    for target in LINK.findall(text):
        target = unquote(target.split("#", 1)[0])
        if re.match(r"^(?:[a-z]+:|/)", target, re.I) or not target.endswith(".md"):
            continue
        card = (base / target).resolve()
        if card.parent.name == "cards":
            found.append((target, card))
    return found


def check(path: Path, root: Path = ROOT, max_age: int = 90, today: dt.date | None = None,
          min_papers: int = 3) -> tuple[list[str], list[str]]:
    """Return (errors, notes) for one survey."""
    errors, notes = [], []
    root, path = Path(root).resolve(), Path(path)
    path = path if path.is_absolute() else root / path
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        return [f"cannot read the survey: {exc.strerror or exc}"], notes
    prose = FENCE.sub("", text)

    search = header(prose, ("检索", "search"))
    dates = [dt.date(*map(int, found)) for found in DATE.findall(search or "") if 1 <= int(found[1]) <= 12 and 1 <= int(found[2]) <= 31]
    if not search or PLACEHOLDER.search(search):
        errors.append("the search is not on record: fill the '检索 / Search' line with the search terms, sources, date and inclusion criteria")
    elif not dates:
        errors.append("the '检索 / Search' line has no date (YYYY-MM-DD): a survey is only as recent as its search")
    else:
        age = ((today or dt.date.today()) - max(dates)).days
        if age > max_age:
            notes.append(f"the search is {age} days old (last date on record {max(dates)}); look for newer work before relying on it")
    scope = header(prose, ("阅读范围", "read(?:ing)? scope"))
    if not scope or PLACEHOLDER.search(scope):
        errors.append("the reading scope is not stated: say for each paper whether it was read in full, in part (which sections) or abstract only")

    heading = SECTION.search(prose)
    if not heading:
        errors.append("no section '对本方向的检验 / Tests of this direction': the five questions of the literature gate are not answered")
        return errors, notes
    rest = prose[heading.end():]
    following = re.search(r"^#{1," + str(len(heading.group(1))) + r"}[ \t]+", rest, re.M)
    section = rest[:following.start()] if following else rest
    rows = [[cell.strip() for cell in line.strip().strip("|").split("|")] for line in section.splitlines()
            if line.strip().startswith("|") and not re.fullmatch(r"\|?[\s:|-]+\|?", line.strip())]
    cards: dict[Path, dict] = {}
    for target, card in card_links(prose, path.parent):  # every card the survey names counts toward what was read
        if card.is_file():
            cards.setdefault(card, card_facts(card))
        elif f"the linked card {target} does not exist" not in errors:
            errors.append(f"the linked card {target} does not exist")
    for card, facts in sorted(cards.items()):
        if facts["depth"] == "unstated":
            errors.append(f"{card.name} does not say how much of the paper was read: its '阅读范围 / reading scope' line "
                          "names one of full text, some sections (which) or abstract only")
    answers: dict[str, list[str]] = {}
    for cells in rows[1:]:  # the first row is the table header
        question = next((name for name, words in QUESTIONS.items() if cells and any(word in cells[0].casefold() for word in words)), None)
        if question:
            answers.setdefault(question, cells)
    for question in QUESTIONS:
        row = answers.get(question)
        if row is None:
            errors.append(f"{question}: no row answers it")
            continue
        found, meaning = (row[1] if len(row) > 1 else ""), (row[2] if len(row) > 2 else "")
        linked = [card for _, card in card_links(found, path.parent) if card in cards]
        if linked and not any(cards[card]["depth"] == "read" for card in linked):
            errors.append(f"{question}: answered only from papers read at abstract level; read the method and the experiments, or record it as not found")
        elif not linked:
            if not NOT_FOUND.search(found):
                errors.append(f"{question}: neither a claim card nor '未找到 / not found' with the scope searched")
            elif len(re.sub(r"\s", "", NOT_FOUND.sub("", found))) < 4:
                errors.append(f"{question}: 'not found' without the scope that was searched")
        if not meaning or PLACEHOLDER.search(meaning):
            errors.append(f"{question}: the row does not say what it means for the direction (depends on it, can be tested by it, or unrelated)")
    read = sum(facts["depth"] == "read" for facts in cards.values())
    if read < min_papers:
        errors.append(f"{read} paper(s) read beyond the abstract; a survey for a change of direction starts from three to five recent "
                      f"papers and follows what they cite (minimum {min_papers}). If the user decided to go ahead on less, "
                      "record that decision as a skipped survey instead")

    unverified = 0
    for card, facts in sorted(cards.items()):
        full = (root / facts["cache"]) if facts["cache"] else None
        if not full or not full.is_file():
            unverified += 1
            continue
        done = subprocess.run([sys.executable, str(Path(__file__).with_name("check_quotes.py")), str(card), str(full)],
                              capture_output=True, text=True)
        if done.returncode:
            lines = [line for line in done.stdout.splitlines() if line.strip()]
            errors.append(f"quotes in {card.name} do not verify: " + (lines[-1] if lines else "check_quotes.py failed"))
    if unverified:
        notes.append(f"{unverified} of {len(cards)} card(s) could not be re-verified here: their full text is not cached on this machine")
    abstract = sum(facts["depth"] == "abstract" for facts in cards.values())
    notes.append(f"{len(cards)} claim card(s) linked, {read} read beyond the abstract"
                 + (f", {abstract} at abstract level only" if abstract else ""))
    return errors, notes


def main() -> int:
    cli = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    cli.add_argument("survey", type=Path)
    cli.add_argument("--root", type=Path, default=ROOT)
    cli.add_argument("--max-age", type=int, default=90, metavar="DAYS")
    cli.add_argument("--min-papers", type=int, default=3, metavar="N", help="claim cards read beyond the abstract (default 3)")
    args = cli.parse_args()
    errors, notes = check(args.survey, args.root, args.max_age, min_papers=args.min_papers)
    for note in notes:
        print("NOTE:", note)
    for error in errors:
        print("ERROR:", error)
    print("survey covers the five questions of the literature gate" if not errors else f"{len(errors)} problem(s); the survey does not pass the gate yet")
    return int(bool(errors))


if __name__ == "__main__":
    sys.exit(main())
