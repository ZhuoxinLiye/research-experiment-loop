"""Full-text anchors and quote checking, offline: no test here touches the network."""
import gzip
import io
import json
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path

import pytest

import check_quotes
import fetch_paper
from conftest import REPO

FIXTURE = REPO / "tests/fixtures/latexml_sample.html"
CHECK = REPO / "scripts/literature/check_quotes.py"
FETCH = REPO / "scripts/literature/fetch_paper.py"


@pytest.fixture
def fulltext(tmp_path):
    pytest.importorskip("bs4")
    pytest.importorskip("lxml")
    text, counts = fetch_paper.html_to_fulltext(FIXTURE.read_bytes(), ["# Toy paper", ""])
    assert counts == {"paragraphs": 5, "headings": 3, "figures": 1, "tables": 1, "algorithms": 0,
                      "equations": 1, "references": 1, "uncovered": 0}
    folder = tmp_path / "toy"
    folder.mkdir()
    path = folder / "fulltext.md"
    path.write_text(text, encoding="utf-8")
    return path


def verdict(card_text, *fulltexts, tmp_path):
    card = tmp_path / "card.md"
    card.write_text(card_text, encoding="utf-8")
    done = subprocess.run([sys.executable, CHECK, card, *fulltexts], capture_output=True, text=True)
    return done.returncode, done.stdout


def test_fulltext_gives_every_block_a_stable_anchor(fulltext):
    lines = fulltext.read_text(encoding="utf-8").splitlines()
    assert "## [S1] 1 Introduction" in lines and "## [bib] References" in lines
    assert "[abs.p1] We test whether standardizing inputs changes the accuracy of a nearest-centroid classifier on synthetic data." in lines
    assert "[S1.I1.i1.p1.1] - We establish a paired comparison in which both conditions share data and seeds." in lines
    assert "[S2.T1] 表: Table 1: Accuracy by condition." in lines and "    | standardized | 0.85 |" in lines
    assert "[S2.E1] 式(1): $d=a_{s}-a_{r}$" in lines
    assert "[S2.F1] 图: Figure 1: Paired differences per seed." in lines
    assert "[bib.bib1] A. Author and B. Author. A prior study of feature scaling. 2020." in lines
    intro = next(line for line in lines if line.startswith("[S1.p1.1]"))
    assert "[脚注1: The assumption is rarely tested on matched seeds.]" in intro and "$0.14$" in intro


def test_a_page_that_is_not_a_paper_is_rejected():
    pytest.importorskip("bs4")
    with pytest.raises(ValueError, match="not a LaTeXML document"):
        fetch_paper.html_to_fulltext(b"<html><body><p>Access denied</p></body></html>", [])


def test_quotes_must_occur_under_the_anchor_they_cite(fulltext, tmp_path):
    good = ("- 主张：只有一个特征方差特别大时才有增益。原句 [S1.p1.1]：“we observe a mean gain of … but only when one feature has a much larger variance”\n"
            "- 表中数值 [S2.T1]：“standardized | 0.85”\n"
            "- 大小写、空白和引号变体不影响匹配 [S1.I1.i1.p1.1]：“We  establish a PAIRED comparison”\n"
            "- 中文强调不当作原句 [S2.p1.1]：“只在尺度不一致时出现”\n")
    code, out = verdict(good, fulltext, tmp_path=tmp_path)
    assert code == 0 and "3/3 quotes verified; 0 unknown anchors; 0 unbound English quotes" in out

    code, out = verdict("原句 [S2.p1.1]：“We establish a paired comparison in which both conditions share data and seeds.”\n",
                        fulltext, tmp_path=tmp_path)
    assert code == 1 and "WRONG ANCHOR [S2.p1.1]" in out and "toy:S1.I1.i1.p1.1" in out

    code, out = verdict("原句 [S1.p1.1]：“scaling always improves accuracy”\n", fulltext, tmp_path=tmp_path)
    assert code == 1 and "NOT FOUND   [S1.p1.1]" in out and "0/1 quotes verified" in out

    # fragments around an ellipsis must appear in order
    code, out = verdict("原句 [S1.p1.1]：“but only when one feature … we observe a mean gain”\n", fulltext, tmp_path=tmp_path)
    assert code == 1 and "NOT FOUND" in out

    code, out = verdict("见 [S9.p1] 的讨论。\n", fulltext, tmp_path=tmp_path)
    assert code == 1 and "UNKNOWN ANCHOR [S9.p1]" in out

    code, out = verdict("论文说“The gain does not appear when all features share one scale.”，没有给编号。\n", fulltext, tmp_path=tmp_path)
    assert code == 0 and "UNBOUND" in out and "1 unbound English quotes" in out


def test_one_card_can_quote_several_papers(fulltext, tmp_path):
    other = tmp_path / "other"
    other.mkdir()
    (other / "fulltext.md").write_text("# Other\n\n## [S1] 1 Setup\n[S1.p1.1] We repeat the comparison with a linear probe.\n", encoding="utf-8")
    card = ("甲 [S1.p1.1]：“Scaling inputs is widely assumed to help distance-based classifiers”\n"
            "乙 [S1.p1.1]：“We repeat the comparison with a linear probe.”\n")
    code, out = verdict(card, fulltext, other / "fulltext.md", tmp_path=tmp_path)
    assert code == 0 and "2/2 quotes verified" in out
    code, out = verdict(card, fulltext, tmp_path=tmp_path)
    assert code == 1 and "NOT FOUND" in out


def test_nested_quotes_and_distant_anchors():
    text = "原句 [S1.p1]：“the model “hallucinates” objects” 之后的文字。另一个编号 [S2.p3] 隔了很远很远很远很远很远很远很远很远很远很远很远很远很远很远很远很远很远的地方才出现“far away quote text”"
    assert check_quotes.find_quotes(text) == [("S1.p1", "the model “hallucinates” objects")]
    assert check_quotes.contains(check_quotes.norm("A–B  “quoted” text"), "a-b \"quoted\" TEXT")


def make_tar(members, compress=True):
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz" if compress else "w") as archive:
        for name, body in members:
            info = tarfile.TarInfo(name)
            info.size = len(body)
            archive.addfile(info, io.BytesIO(body))
    return buffer.getvalue()


def test_latex_source_is_stored_as_inert_data(tmp_path):
    folder = tmp_path / "cache/2601.00001"
    folder.mkdir(parents=True)
    assert fetch_paper.save_source(make_tar([("main.tex", b"\\documentclass{article}"), ("sec/intro.tex", b"Intro")]), folder) == "extracted"
    assert (folder / "src/main.tex").read_bytes() == b"\\documentclass{article}" and (folder / "src/sec/intro.tex").is_file()

    # a member that climbs out of src/: nothing is extracted, the bytes are kept for inspection
    status = fetch_paper.save_source(make_tar([("ok.tex", b"fine"), ("../escaped.tex", b"payload")]), folder)
    assert status.startswith("unsafe archive not extracted") and status.endswith("-> src/source.bin")
    assert sorted(p.name for p in (folder / "src").iterdir()) == ["source.bin"]
    assert not (folder / "escaped.tex").exists()

    # an absolute member name is re-rooted inside src/ by the extraction filter, never written where it points
    outside = tmp_path / "outside.tex"
    assert fetch_paper.save_source(make_tar([(str(outside), b"payload")]), folder) == "extracted"
    assert not outside.exists()
    assert [p for p in (folder / "src").rglob("outside.tex")] and all(folder / "src" in p.parents for p in (folder / "src").rglob("*"))

    assert fetch_paper.save_source(gzip.compress(b"\\section{Only file}"), folder) == "single gzipped file -> src/main.tex"
    assert (folder / "src/main.tex").read_bytes() == b"\\section{Only file}"
    assert fetch_paper.save_source(b"%PDF-1.5 ...", folder) == "author submitted PDF only"
    assert fetch_paper.save_source(b"", folder) == "unavailable"
    assert fetch_paper.save_source(b"not an archive", folder) == "unknown format -> src/source.bin"


def test_latex_source_is_not_unpacked_by_a_python_without_extraction_filters(tmp_path, monkeypatch):
    """Pythons before 3.12 (and before the 3.10.12 / 3.11.4 security releases) cannot confine archive members."""
    monkeypatch.delattr(tarfile, "data_filter")
    folder = tmp_path / "paper"
    folder.mkdir()
    archive = make_tar([("main.tex", b"\\documentclass{article}")])
    status = fetch_paper.save_source(archive, folder)
    assert status == "unsafe archive not extracted (NoExtractionFilter) -> src/source.bin"
    assert sorted(p.name for p in (folder / "src").iterdir()) == ["source.bin"]
    assert (folder / "src/source.bin").read_bytes() == archive
    # a source that is one gzipped file was never unpacked as an archive, so it is still read
    assert fetch_paper.save_source(gzip.compress(b"\\section{Only file}"), folder) == "single gzipped file -> src/main.tex"


def minimal_pdf(lines):
    """A one-page PDF with the given text lines, built by hand so the test needs no PDF library."""
    stream = "BT /F1 12 Tf 72 720 Td " + " ".join(f"({line}) Tj 0 -60 Td" for line in lines) + " ET"
    objects = [
        "<< /Type /Catalog /Pages 2 0 R >>",
        "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
        f"<< /Length {len(stream)} >>\nstream\n{stream}\nendstream",
        "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    body, offsets = "%PDF-1.4\n", []
    for number, content in enumerate(objects, 1):
        offsets.append(len(body))
        body += f"{number} 0 obj\n{content}\nendobj\n"
    xref = len(body)
    body += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n" + "".join(f"{offset:010d} 00000 n \n" for offset in offsets)
    body += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n"
    return body.encode("latin-1")


@pytest.mark.skipif(shutil.which("pdftotext") is None, reason="pdftotext (poppler-utils) is not installed")
def test_a_local_pdf_becomes_page_anchored_text_that_quotes_can_be_checked_against(tmp_path):
    pdf = tmp_path / "local paper.pdf"
    pdf.write_bytes(minimal_pdf(["Standardization helps only when feature scales differ.", "The effect vanishes on isotropic data."]))
    done = subprocess.run([sys.executable, FETCH, pdf, "--out", tmp_path / "cache", "--name", "toy-pdf"], capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    folder = tmp_path / "cache/toy-pdf"
    meta = json.loads((folder / "meta.json").read_text(encoding="utf-8"))
    assert meta["fulltext_from"] == "pdf" and meta["pdf_counts"]["pages"] == 1 and meta["pdf_counts"]["blocks"] >= 1
    text = (folder / "fulltext.md").read_text(encoding="utf-8")
    assert "## [p1] 第 1 页" in text and "[p1.1] Standardization helps only when feature scales differ." in text
    code, out = verdict("原句 [p1.1]：“Standardization helps only when feature scales differ.”\n", folder / "fulltext.md", tmp_path=tmp_path)
    assert code == 0 and "1/1 quotes verified" in out


def test_inputs_that_are_not_papers_are_refused_without_network(tmp_path):
    done = subprocess.run([sys.executable, FETCH, "not-a-paper", "--out", tmp_path], capture_output=True, text=True)
    assert done.returncode != 0 and "not an arXiv id, PDF URL or local PDF" in done.stderr
    assert list(tmp_path.iterdir()) == []
