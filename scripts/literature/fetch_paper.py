#!/usr/bin/env python3
"""Fetch a paper's full text into a local cache with stable paragraph anchors.

Used by the research-literature-claims and research-close-reading skills.
Every quote written into a claim card or close-reading ledger must be found
in the ``fulltext.md`` this script writes (check with ``check_quotes.py``).

Inputs:
  * an arXiv id (``2601.20279`` or ``2601.20279v2``) or arXiv abs/html/pdf URL;
  * a URL ending in ``.pdf`` (CVF open access, OpenReview, ...);
  * a local PDF path.

For arXiv papers the script stores, under ``<out>/<id>/``:
  meta.json       arXiv API metadata (version, dates, comment, journal_ref)
  paper.html      arXiv HTML (LaTeXML) when available
  fulltext.md     reading text; every block starts with an anchor such as
                  [S3.SS1.p2] (section 3.1, paragraph 2), [S4.T1] (table),
                  [S3.E5] (equation), [A2.p1] (appendix), [bib.bib12] (reference);
                  without HTML it is built from the PDF with [p5.3] anchors
                  (page 5, block 3)
  paper.pdf       the PDF (figures are read from its pages)
  pdf_pages.txt   pdftotext output with page markers
  src/            the LaTeX source (extracted with tarfile's "data" filter;
                  never built or executed)

Downloaded files are untrusted data: nothing here executes them.
"""
from __future__ import annotations

import argparse
import datetime as dt
import gzip
import io
import json
import re
import shutil
import subprocess
import sys
import tarfile
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
DEFAULT_OUT = REPO / "docs/literature/.cache"
UA = "Mozilla/5.0 (research-literature-claims fetch_paper.py)"
ARXIV_RE = re.compile(r"(\d{4}\.\d{4,5})(v\d+)?")
MAX_SOURCE_BYTES = 60 * 1024 * 1024


def get(url: str, timeout: int = 60) -> tuple[int, bytes, str]:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, resp.read(), resp.geturl()
    except urllib.error.HTTPError as err:
        return err.code, b"", url
    except (urllib.error.URLError, TimeoutError) as err:
        print(f"warning: {url}: {err}", file=sys.stderr)
        return 0, b"", url


def squash(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


# ---------------------------------------------------------------- arXiv API

def arxiv_meta(arxiv_id: str) -> dict:
    status, body, _ = get(f"https://export.arxiv.org/api/query?id_list={arxiv_id}")
    if status != 200 or not body:
        return {"arxiv_id": arxiv_id, "error": f"arXiv API status {status}"}
    ns = {"a": "http://www.w3.org/2005/Atom", "x": "http://arxiv.org/schemas/atom"}
    entry = ET.fromstring(body).find("a:entry", ns)
    if entry is None:
        return {"arxiv_id": arxiv_id, "error": "no entry"}

    def text(path: str) -> str | None:
        node = entry.find(path, ns)
        return squash(node.text) if node is not None and node.text else None

    return {
        "arxiv_id": arxiv_id,
        "id_with_version": (text("a:id") or "").rsplit("/", 1)[-1],
        "title": text("a:title"),
        "authors": [squash(n.text or "") for n in entry.findall("a:author/a:name", ns)],
        "published": text("a:published"),
        "updated": text("a:updated"),
        "comment": text("x:comment"),
        "journal_ref": text("x:journal_ref"),
        "primary_category": (entry.find("x:primary_category", ns).attrib.get("term")
                             if entry.find("x:primary_category", ns) is not None else None),
    }


# ------------------------------------------------------------- HTML parsing

def html_to_fulltext(html: bytes, header: list[str]) -> tuple[str, dict]:
    from bs4 import BeautifulSoup, NavigableString  # system python3 has bs4

    soup = BeautifulSoup(html, "lxml")
    if soup.find(class_="ltx_document") is None:
        raise ValueError("not a LaTeXML document")
    for node in soup.select("script, style, nav, header.ltx_page_header, footer, .ltx_page_footer"):
        node.decompose()
    for note in soup.select("span.ltx_note"):
        mark = note.find(class_="ltx_note_mark")
        content = note.find(class_="ltx_note_content")
        if content is not None:
            for m in content.find_all(class_="ltx_note_mark"):
                m.decompose()
        label = squash(mark.get_text()) if mark else ""
        body = squash(content.get_text(" ")) if content else ""
        note.replace_with(NavigableString(f" [脚注{label}: {body}] "))
    for math in soup.find_all("math"):
        alt = math.get("alttext") or squash(math.get_text(" "))
        math.replace_with(NavigableString(f" ${alt}$ "))

    lines = list(header)
    counts = {"paragraphs": 0, "headings": 0, "figures": 0, "tables": 0, "algorithms": 0,
              "equations": 0, "references": 0}
    seen: dict[str, int] = {}
    emitted: set[int] = set()
    emitted_floats: set[int] = set()

    def anchor_of(node, fallback: str) -> str:
        for parent in [node, *node.parents]:
            ident = getattr(parent, "get", lambda *_: None)("id")
            if ident:
                base = ident
                break
        else:
            base = fallback
        seen[base] = seen.get(base, 0) + 1
        return base if seen[base] == 1 else f"{base}#{seen[base]}"

    def inside(node, selector_classes: tuple[str, ...], tags: tuple[str, ...] = ()) -> bool:
        for parent in node.parents:
            classes = parent.get("class") or []
            if parent.name in tags or any(c in classes for c in selector_classes):
                return True
        return False

    def table_rows(node) -> list[str]:
        rows = []
        for tr in node.find_all(lambda t: t.name == "tr" or "ltx_tr" in (t.get("class") or [])):
            cells = tr.find_all(lambda t: t.name in ("td", "th") or any(
                c in (t.get("class") or []) for c in ("ltx_td", "ltx_th")), recursive=False)
            if not cells:
                cells = tr.find_all(lambda t: t.name in ("td", "th"))
            row = " | ".join(squash(c.get_text(" ")) for c in cells)
            if row.strip(" |"):
                rows.append(f"    | {row} |")
        return rows

    abstract = soup.find(class_="ltx_abstract")
    if abstract is not None:
        lines.append("## [abs] Abstract")
        for i, p in enumerate(abstract.find_all("p"), 1):
            lines.append(f"[abs.p{i}] {squash(p.get_text(' '))}")
            counts["paragraphs"] += 1
        lines.append("")

    heading_tags = {"h2": "##", "h3": "###", "h4": "####", "h5": "#####", "h6": "######"}
    for node in soup.find_all(True):
        classes = node.get("class") or []
        if abstract is not None and (node is abstract or abstract in node.parents):
            continue
        if node.name in heading_tags and any(c.startswith("ltx_title") for c in classes):
            if inside(node, ("ltx_figure", "ltx_table", "ltx_abstract")):
                continue
            section = node.parent
            ident = section.get("id") if section is not None and section.get("id") else ""
            title = squash(node.get_text(" "))
            if "ltx_bibliography" in (section.get("class") or []) if section is not None else False:
                ident = "bib"
            lines.append("")
            lines.append(f"{heading_tags[node.name]} [{ident}] {title}" if ident else f"{heading_tags[node.name]} {title}")
            counts["headings"] += 1
        elif node.name == "figure" and any(c in classes for c in ("ltx_figure", "ltx_table", "ltx_float")):
            # A container whose panels carry their own ids (subfigures, a table or an
            # algorithm placed inside a figure) is emitted panel by panel.
            if node.find("figure", id=True) is not None:
                own = node.find("figcaption", recursive=False)
                panels = "、".join(f["id"] for f in node.find_all("figure", id=True))
                text = f"（含 {panels}）" + (f" {squash(own.get_text(' '))}" if own is not None else "")
                lines.append(f"[{anchor_of(node, 'fig')}] 图组: {text}")
                emitted_floats.add(id(node))
                continue
            if not node.get("id") and inside(node, (), ("figure",)):
                continue  # anonymous panel: part of the enclosing float
            ident = node.get("id") or ""
            if "ltx_float_algorithm" in classes or re.search(r"(^|\.)alg\d+$", ident):
                kind = "算法"
            elif "ltx_table" in classes or re.search(r"\.T\d+$", ident):
                kind = "表"
            else:
                kind = "图"
            caption = node.find("figcaption")
            cap = squash(caption.get_text(" ")) if caption else ""
            lines.append(f"[{anchor_of(node, 'fig')}] {kind}: {cap}")
            counts[{"表": "tables", "图": "figures", "算法": "algorithms"}[kind]] += 1
            emitted_floats.add(id(node))
            if kind == "表":
                lines.extend(table_rows(node))
            elif kind == "算法":
                for n, line in enumerate(node.select("div.ltx_listingline"), 1):
                    text = squash(line.get_text(" "))
                    if text:
                        lines.append(f"    | 第 {n} 行 | {text} |")
        elif node.name == "table" and any(c in classes for c in ("ltx_equation", "ltx_equationgroup")):
            if inside(node, ("ltx_equation", "ltx_equationgroup", "ltx_figure", "ltx_table")):
                continue
            tag = node.find(class_="ltx_tag_equation")
            label = squash(tag.get_text()) if tag else ""
            body = squash(node.get_text(" "))
            if label:
                body = body.replace(label, "").strip()
            lines.append(f"[{anchor_of(node, 'eq')}] 式{label}: {body}")
            counts["equations"] += 1
        elif node.name == "li" and "ltx_bibitem" in classes:
            lines.append(f"[{anchor_of(node, 'bib')}] {squash(node.get_text(' '))}")
            counts["references"] += 1
        elif node.name in ("p", "span") and "ltx_p" in classes:
            # span.ltx_p carries text inside boxes and minipages (e.g. a framed key claim)
            if inside(node, ("ltx_figure", "ltx_table", "ltx_equation", "ltx_equationgroup",
                             "ltx_bibitem", "ltx_abstract", "ltx_caption", "ltx_p"), ("figure", "figcaption")):
                continue
            text = squash(node.get_text(" "))
            if not text:
                continue
            bullet = "- " if inside(node, ("ltx_item",), ("li",)) else ""
            lines.append(f"[{anchor_of(node, 'p')}] {bullet}{text}")
            counts["paragraphs"] += 1
            emitted.add(id(node))

    # Completeness check: every paragraph container must have produced output.
    uncovered = []
    for para in soup.select("div.ltx_para"):
        if inside(para, ("ltx_figure", "ltx_table", "ltx_bibitem", "ltx_abstract", "ltx_para")):
            continue
        if any(id(d) in emitted for d in para.find_all(True)):
            continue
        if para.find(lambda t: any(c in (t.get("class") or []) for c in (
                "ltx_equation", "ltx_equationgroup", "ltx_figure", "ltx_table"))):
            continue
        text = squash(para.get_text(" "))
        if text:
            uncovered.append(f"[{para.get('id') or 'para'}] {text}")
    for float_node in soup.find_all("figure", id=True):
        if id(float_node) not in emitted_floats:
            caption = float_node.find("figcaption")
            uncovered.append(f"[{float_node['id']}] (未输出的图表或算法) "
                             f"{squash(caption.get_text(' ')) if caption else squash(float_node.get_text(' '))[:300]}")
    if uncovered:
        lines += ["", "## [uncovered] 未归位内容（解析时没有放进正文位置，按编号对照原文）", *uncovered]
    counts["uncovered"] = len(uncovered)
    return "\n".join(lines).rstrip() + "\n", counts


# -------------------------------------------------------------- PDF parsing

def pdf_pages(pdf: Path) -> list[str]:
    out = subprocess.run(["pdftotext", "-enc", "UTF-8", str(pdf), "-"],
                         capture_output=True, check=True).stdout.decode("utf-8", "replace")
    pages = out.split("\f")
    return pages[:-1] if pages and not pages[-1].strip() else pages


def write_pdf_text(pdf: Path, folder: Path, header: list[str], build_fulltext: bool) -> dict:
    pages = pdf_pages(pdf)
    with (folder / "pdf_pages.txt").open("w", encoding="utf-8") as fh:
        for i, page in enumerate(pages, 1):
            fh.write(f"===== 第 {i} 页 =====\n{page}\n")
    counts = {"pages": len(pages)}
    if build_fulltext:
        lines = list(header)
        blocks = 0
        for i, page in enumerate(pages, 1):
            lines.append(f"\n## [p{i}] 第 {i} 页")
            for k, block in enumerate([b for b in re.split(r"\n\s*\n", page) if squash(b)], 1):
                lines.append(f"[p{i}.{k}] {squash(block)}")
                blocks += 1
        (folder / "fulltext.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
        counts["blocks"] = blocks
    return counts


# ------------------------------------------------------------ LaTeX source

class NoExtractionFilter(Exception):
    """This Python cannot check where archive members land (filters came with 3.12, 3.11.4 and 3.10.12)."""


# What makes an archive from the network unsafe to unpack. FilterError is missing on a Python without filters.
UNSAFE_ARCHIVE = (NoExtractionFilter, *([tarfile.FilterError] if hasattr(tarfile, "FilterError") else []))


def save_source(data: bytes, folder: Path) -> str:
    if not data:
        return "unavailable"
    if len(data) > MAX_SOURCE_BYTES:
        return f"skipped ({len(data)} bytes)"
    if data[:4] == b"%PDF":
        return "author submitted PDF only"
    src = folder / "src"
    if src.exists():
        shutil.rmtree(src)
    src.mkdir()
    try:
        with tarfile.open(fileobj=io.BytesIO(data), mode="r:*") as tar:
            if not hasattr(tarfile, "data_filter"):
                raise NoExtractionFilter
            tar.extractall(src, filter="data")
        return "extracted"
    except UNSAFE_ARCHIVE as err:
        # A member tried to leave src/ (absolute path, "..", link, device), or this Python cannot
        # check that. Keep the bytes, extract nothing.
        shutil.rmtree(src)
        src.mkdir()
        (src / "source.bin").write_bytes(data)
        return f"unsafe archive not extracted ({type(err).__name__}) -> src/source.bin"
    except tarfile.TarError:
        pass
    try:
        (src / "main.tex").write_bytes(gzip.decompress(data))
        return "single gzipped file -> src/main.tex"
    except OSError:
        (src / "source.bin").write_bytes(data)
        return "unknown format -> src/source.bin"


# --------------------------------------------------------------------- main

def fetch_arxiv(arxiv_id: str, version: str | None, out: Path, args) -> Path:
    folder = out / arxiv_id
    folder.mkdir(parents=True, exist_ok=True)
    today = dt.date.today().isoformat()
    meta = arxiv_meta(arxiv_id)
    meta["fetched"] = today
    vid = f"{arxiv_id}{version}" if version else (meta.get("id_with_version") or arxiv_id)
    meta["read_version"] = vid
    header = [f"# {meta.get('title') or arxiv_id}", "",
              f"- arXiv: {vid}；首版 {meta.get('published')}；本版更新 {meta.get('updated')}；取得 {today}",
              f"- 作者备注（comment）：{meta.get('comment')}",
              f"- journal_ref：{meta.get('journal_ref')}", ""]
    time.sleep(1)
    status, html, final_url = get(f"https://arxiv.org/html/{vid}")
    meta["html_url"] = final_url if status == 200 else None
    fulltext_from = None
    if status == 200 and html:
        (folder / "paper.html").write_bytes(html)
        try:
            text, counts = html_to_fulltext(html, header + [f"- 正文来源：{final_url}（arXiv HTML）", ""])
            (folder / "fulltext.md").write_text(text, encoding="utf-8")
            meta["fulltext_counts"] = counts
            fulltext_from = "html"
        except ValueError as err:
            meta["html_error"] = str(err)
    else:
        meta["html_error"] = f"status {status}"
    if not args.no_pdf:
        time.sleep(1)
        status, pdf, _ = get(f"https://arxiv.org/pdf/{vid}")
        if status == 200 and pdf[:4] == b"%PDF":
            (folder / "paper.pdf").write_bytes(pdf)
            counts = write_pdf_text(folder / "paper.pdf", folder,
                                    header + [f"- 正文来源：https://arxiv.org/pdf/{vid}（PDF 文字，无 HTML）", ""],
                                    build_fulltext=fulltext_from is None)
            meta["pdf_counts"] = counts
            fulltext_from = fulltext_from or "pdf"
        else:
            meta["pdf_error"] = f"status {status}"
    if not args.no_source:
        time.sleep(1)
        status, data, _ = get(f"https://arxiv.org/e-print/{vid}", timeout=120)
        meta["source"] = save_source(data if status == 200 else b"", folder)
    meta["fulltext_from"] = fulltext_from
    (folder / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    return folder


def fetch_pdf(source: str, out: Path, name: str | None) -> Path:
    stem = name or re.sub(r"[^A-Za-z0-9._-]+", "_", Path(source.split("?")[0]).stem)[:80]
    folder = out / stem
    folder.mkdir(parents=True, exist_ok=True)
    pdf = folder / "paper.pdf"
    if re.match(r"https?://", source):
        status, data, _ = get(source, timeout=120)
        if status != 200 or data[:4] != b"%PDF":
            sys.exit(f"error: {source} returned status {status}, not a PDF")
        pdf.write_bytes(data)
    else:
        shutil.copyfile(source, pdf)
    today = dt.date.today().isoformat()
    header = [f"# {stem}", "", f"- 正文来源：{source}（PDF 文字）；取得 {today}", ""]
    counts = write_pdf_text(pdf, folder, header, build_fulltext=True)
    meta = {"source": source, "fetched": today, "fulltext_from": "pdf", "pdf_counts": counts}
    (folder / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    return folder


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("paper", help="arXiv id/URL, PDF URL, or local PDF path")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--name", help="cache folder name for non-arXiv PDFs")
    parser.add_argument("--no-pdf", action="store_true")
    parser.add_argument("--no-source", action="store_true")
    args = parser.parse_args()

    match = ARXIV_RE.search(args.paper)
    is_pdf = args.paper.lower().split("?")[0].endswith(".pdf") and "arxiv.org" not in args.paper
    if Path(args.paper).is_file() or is_pdf:
        folder = fetch_pdf(args.paper, args.out, args.name)
    elif match:
        folder = fetch_arxiv(match.group(1), match.group(2), args.out, args)
    else:
        sys.exit("error: not an arXiv id, PDF URL or local PDF")
    meta = json.loads((folder / "meta.json").read_text(encoding="utf-8"))
    print(json.dumps({k: meta.get(k) for k in (
        "read_version", "title", "comment", "fulltext_from", "fulltext_counts",
        "pdf_counts", "source", "html_error", "pdf_error")}, ensure_ascii=False, indent=2))
    print(f"folder: {folder}")


if __name__ == "__main__":
    main()
