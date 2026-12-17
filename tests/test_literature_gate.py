"""A change of direction is surveyed, or skipped by the user's recorded decision: checked where it is written down."""
import datetime as dt
import re

import pytest
import yaml

import check_synthesis
from check_research_docs import check
from conftest import REPO, git, run_script, write_change

CHANGE = "scale-ablation"
DECISIONS = "docs/research/decisions.md"
SURVEY = "docs/literature/syntheses/2026-01-04-scaling.md"
CARDS = {
    "2601.00001-paired": "全文；代码核对：没做",
    "2601.00002-highdim": "部分小节（第 3、4 节）；代码核对：没做",
    "2601.00003-premise": "全文；代码核对：做了",
}
ROWS = {
    "最接近的先例": ("[甲](../cards/2601.00001-paired.md) 按种子配对比较了两种预处理", "本方案依赖它：沿用同种子配对"),
    "对前提不利的结果": ("[乙](../cards/2601.00002-highdim.md) 在高维数据上没有观察到增益", "本方案的实验能区分它：加入高维切片"),
    "难以超过的简单基线": ("未找到；检索范围：arXiv 2023–2026，检索词 scaling baseline centroid", "与本方向无关，只记录"),
    "已发表主张之间的矛盾": ("[甲](../cards/2601.00001-paired.md) 与 [乙](../cards/2601.00002-highdim.md) 结论相反，条件不同",
                    "本方案的实验能区分它"),
    "被默认但未检验的前提": ("[丙](../cards/2601.00003-premise.md) 把各特征同尺度当作前提使用，未检验", "本方案依赖它：需加一项对照"),
}


def survey_text(rows=ROWS, search="检索词 feature scaling nearest centroid；来源 arXiv 与 ACL Anthology；日期 2026-01-04；纳入近三年工作",
                scope="甲、丙全文；乙部分小节（第 3、4 节）", section="对本方向的检验"):
    table = "".join(f"| {name} | {found} | {meaning} |\n" for name, (found, meaning) in rows.items())
    return (f"# 标准化是否改变最近质心分类的准确率：文献综述（2026-01-04）\n\n- 问题表：1. 标准化是否改变准确率\n- 检索：{search}\n"
            f"- 阅读范围：{scope}\n\n## 结论\n\n| 结论 | 支持它的来源 | 条件能否对齐 | 独立团队数 | 等级与限制 |\n| --- | --- | --- | --- | --- |\n\n"
            f"## {section}\n\n| 要找的 | 找到了什么 | 对本方向意味着什么 |\n| --- | --- | --- |\n{table}\n## 覆盖说明\n\n只检索了 arXiv 与 ACL Anthology。\n")


def write_literature(root, text=None, cards=CARDS):
    for name, scope in cards.items():
        path = root / "docs/literature/cards" / f"{name}.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"# 论文 {name}\n\n- 阅读范围：{scope}\n- 全文缓存：docs/literature/.cache/{name.split('-')[0]}/fulltext.md\n\n## 一句话\n\n有界表述。\n",
                        encoding="utf-8")
    path = root / SURVEY
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(survey_text() if text is None else text, encoding="utf-8")
    return path


def verdict(root, *extra):
    done = run_script(root, "scripts/literature/check_synthesis.py", SURVEY, *extra)
    return done.returncode, done.stdout + done.stderr


def changed(**replaced):
    return {name: replaced.get(name, row) for name, row in ROWS.items() if replaced.get(name, row) is not None}


def test_a_survey_that_answers_the_five_questions_passes(project):
    write_literature(project)
    code, out = verdict(project)
    assert code == 0, out
    assert "3 claim card(s) linked, 3 read beyond the abstract" in out and "survey covers the five questions" in out
    assert "3 of 3 card(s) could not be re-verified here" in out  # no full text is cached in this checkout
    errors, notes = check_synthesis.check(project / SURVEY, project, today=dt.date(2026, 6, 1))
    assert errors == [] and any("the search is 148 days old" in note for note in notes)
    assert not any("days old" in note for note in check_synthesis.check(project / SURVEY, project, today=dt.date(2026, 2, 1))[1])


@pytest.mark.parametrize("text, problem", [
    (survey_text(search="<检索词、来源、日期、纳入标准>"), "the search is not on record"),
    (survey_text(search="检索词 feature scaling；来源 arXiv"), "has no date"),
    (survey_text(scope="<每篇是全文、部分小节还是仅摘要>"), "the reading scope is not stated"),
    (survey_text(section="张力清单"), "no section '对本方向的检验 / Tests of this direction'"),
    # the row about results against the premise is not also taken as the row about premises taken for granted
    (survey_text(changed(**{"被默认但未检验的前提": None})), "premises taken for granted: no row answers it"),
    (survey_text(changed(**{"对前提不利的结果": None})), "results against the premise: no row answers it"),
    (survey_text(changed(**{"难以超过的简单基线": ("未找到", "与本方向无关")})), "simple baselines: 'not found' without the scope"),
    (survey_text(changed(**{"难以超过的简单基线": ("应该没有这样的基线", "与本方向无关")})), "simple baselines: neither a claim card nor"),
    (survey_text(changed(**{"最接近的先例": ("[甲](../cards/2601.00001-paired.md) 做过配对比较", "")})),
     "closest precedent: the row does not say what it means for the direction"),
    (survey_text(changed(**{"最接近的先例": ("[丁](../cards/2601.00009-missing.md)", "本方案依赖它")})),
     "the linked card ../cards/2601.00009-missing.md does not exist"),
])
def test_a_survey_that_leaves_something_out_does_not_pass(project, text, problem):
    write_literature(project, text)
    code, out = verdict(project)
    assert code == 1 and problem in out, out


def test_reading_abstracts_or_too_few_papers_is_not_a_survey(project):
    # one paper read only at abstract level cannot answer a question on its own
    write_literature(project, cards={**CARDS, "2601.00002-highdim": "仅摘要；代码核对：没做"})
    code, out = verdict(project)
    assert code == 1 and "results against the premise: answered only from papers read at abstract level" in out
    assert "2 paper(s) read beyond the abstract" in out and "minimum 3" in out
    # with a second, properly read paper in the same row the question is answered, but two papers are still not a survey
    rows = changed(**{"对前提不利的结果": ("[乙](../cards/2601.00002-highdim.md)、[丙](../cards/2601.00003-premise.md) 都没有观察到增益", "能区分")})
    write_literature(project, survey_text(rows), cards={**CARDS, "2601.00002-highdim": "仅摘要；代码核对：没做"})
    code, out = verdict(project)
    assert code == 1 and "answered only from papers" not in out and "2 paper(s) read beyond the abstract" in out
    code, out = verdict(project, "--min-papers", "2")
    assert code == 0 and "3 claim card(s) linked, 2 read beyond the abstract, 1 at abstract level only" in out

    # a card still carrying the template's three options has not said what was read
    write_literature(project, cards={**CARDS, "2601.00001-paired": "全文 / 部分小节（<哪几节>）/ 仅摘要；代码核对：做了 / 没做"})
    code, out = verdict(project)
    assert code == 1 and "2601.00001-paired.md does not say how much of the paper was read" in out

    # no paper at all: every row says "not found"
    empty = {name: ("未找到；检索范围：arXiv 2023–2026 全部检索词", "与本方向无关") for name in ROWS}
    write_literature(project, survey_text(empty), cards={})
    code, out = verdict(project)
    assert code == 1 and "0 paper(s) read beyond the abstract" in out and "record that decision as a skipped survey instead" in out


def test_quotes_in_the_cards_are_checked_again_where_the_full_text_is_cached(project):
    write_literature(project)
    cache = project / "docs/literature/.cache/2601.00001/fulltext.md"
    cache.parent.mkdir(parents=True)
    cache.write_text("# Paired\n\n## [S1] 1 Introduction\n[S1.p1.1] We pair the two conditions by seed.\n", encoding="utf-8")
    card = project / "docs/literature/cards/2601.00001-paired.md"
    original = card.read_text(encoding="utf-8")
    card.write_text(original + "\n- 原句 [S1.p1.1]：“We pair the two conditions by seed.”\n", encoding="utf-8")
    code, out = verdict(project)
    assert code == 0 and "2 of 3 card(s) could not be re-verified here" in out
    card.write_text(original + "\n- 原句 [S1.p1.1]：“Scaling always helps every classifier.”\n", encoding="utf-8")
    code, out = verdict(project)
    assert code == 1 and "quotes in 2601.00001-paired.md do not verify" in out


def test_an_english_survey_is_read_the_same_way(project):
    for name, scope in (("2601.00001-paired", "full text; code check: not done"), ("2601.00002-highdim", "sections 3 and 4; code check: not done"),
                        ("2601.00003-premise", "full text; code check: done")):
        path = project / "docs/literature/cards" / f"{name}.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"# Paper {name}\n\n- Reading scope: {scope}\n- Full-text cache: docs/literature/.cache/{name}/fulltext.md\n", encoding="utf-8")
    text = ("# Does standardization change accuracy: survey (2026-01-04)\n\n- Questions: 1. does it\n"
            "- Search: terms feature scaling nearest centroid; arXiv and ACL Anthology; 2026-01-04; last three years\n"
            "- Reading scope: A and C in full, B sections 3 and 4\n\n## Tests of this direction\n\n"
            "| Looked for | Found | What it means for the direction |\n| --- | --- | --- |\n"
            "| Closest precedent | [A](../cards/2601.00001-paired.md) pairs by seed | we depend on it |\n"
            "| Results against the premise | [B](../cards/2601.00002-highdim.md) sees no gain in high dimension | our experiment can tell |\n"
            "| Simple baselines that are hard to beat | not found; searched arXiv 2023-2026 for scaling baseline | unrelated |\n"
            "| Contradictions between published claims | [A](../cards/2601.00001-paired.md) against [B](../cards/2601.00002-highdim.md) | our experiment can tell |\n"
            "| Premises taken for granted | [C](../cards/2601.00003-premise.md) assumes equal scales | we depend on it |\n")
    (project / SURVEY).parent.mkdir(parents=True, exist_ok=True)
    (project / SURVEY).write_text(text, encoding="utf-8")
    code, out = verdict(project)
    assert code == 0 and "3 read beyond the abstract" in out, out


def test_the_survey_template_in_the_skill_is_the_one_the_script_reads(project):
    """The skill tells the agent what to write and the script checks it: the two must not drift apart."""
    text = (REPO / ".agents/skills/research-literature-claims/references/consensus.md").read_text(encoding="utf-8")
    template = re.search(r"```markdown\n(# <问题>.*?)\n```", text, re.S).group(1)
    path = project / SURVEY
    path.parent.mkdir(parents=True)
    path.write_text(template, encoding="utf-8")
    errors, _ = check_synthesis.check(path, project)
    joined = "\n".join(errors)
    assert "the search is not on record" in joined and "the reading scope is not stated" in joined  # unfilled, and said so
    assert "no section" not in joined and "no row answers it" not in joined, joined
    for question in check_synthesis.QUESTIONS:
        assert f"{question}: neither a claim card nor" in joined, question


# ------------------------------------------------------------------ where the gate bites

def front(root, name):
    return yaml.safe_load((root / "docs/research" / f"{name}.md").read_text(encoding="utf-8").split("---")[1])


def command(root, *args, expect=0):
    done = run_script(root, "scripts/ops/research_state.py", *args)
    assert done.returncode == expect, done.stdout + done.stderr
    return done.stdout + done.stderr


@pytest.fixture
def designed(initialized):
    root = initialized
    write_change(root, CHANGE)
    (root / DECISIONS).write_text("# 决定记录\n\n## 设计确认\n\n用户 2026-01-05：设计可以。\n\n## 跳过文献\n\n用户 2026-01-05：这次不查文献。\n", encoding="utf-8")
    command(root, "add", CHANGE)
    return root


def test_a_freeze_says_how_the_design_stands_to_the_literature(designed):
    root = designed
    freeze = ("freeze", CHANGE, "--decision", DECISIONS + "#设计确认")
    assert "this project keeps the literature gate" in command(root, *freeze, expect=1)
    assert "give one of --literature, --same-direction-as, not several" in command(
        root, *freeze, "--literature", SURVEY, "--same-direction-as", "DIRECTION", expect=1)
    # "the same direction as before" needs a before that was surveyed, or skipped by the user's decision
    out = command(root, *freeze, "--same-direction-as", "DIRECTION", expect=1)
    assert "DIRECTION has no literature basis on record" in out
    assert "neither an indexed or archived plan nor DIRECTION" in command(root, *freeze, "--same-direction-as", "docs/research/decisions.md", expect=1)

    # skipped: the user's words are on file and the design says so
    out = command(root, *freeze, "--literature-skipped", DECISIONS + "#跳过文献", expect=1)
    assert "design.md has to say so" in out and front(root, "ACTIVE_PLAN")["experiments"][0]["status"] == "design_only"
    design = root / "openspec/changes" / CHANGE / "design.md"
    design.write_text(design.read_text(encoding="utf-8") + "\n## 先例\n\n文献未核查（用户 2026-01-05 决定跳过）。\n", encoding="utf-8")
    assert "is not a file with content" in command(root, *freeze, "--literature-skipped", "docs/research/nowhere.md", expect=1)
    out = command(root, *freeze, "--literature-skipped", DECISIONS + "#跳过文献")
    assert "a change of direction without a literature survey, by the user's decision" in out
    plan = front(root, "ACTIVE_PLAN")["experiments"][0]
    assert plan["direction_change"] is True and plan["literature_skip_ref"] == DECISIONS + "#跳过文献" and check(root)[0] == []
    brief = run_script(root, "scripts/ops/research_context.py").stdout
    assert f"文献依据  未核查（用户决定跳过：{DECISIONS}#跳过文献）" in brief and "方向的文献依据  尚无记录" in brief

    # a later plan may continue that direction; the record says what it inherits, through any number of steps
    for number, earlier in ((2, CHANGE), (3, "follow-up-2")):
        write_change(root, f"follow-up-{number}")
        command(root, "add", f"follow-up-{number}")
        out = command(root, "freeze", f"follow-up-{number}", "--decision", DECISIONS, "--same-direction-as", earlier)
        assert f"continues the direction of {earlier}, which has no literature survey (the user's decision to skip it: {DECISIONS}#跳过文献)" in out
    plan = front(root, "ACTIVE_PLAN")["experiments"][2]
    assert plan["direction_change"] is False and plan["continues_direction_of"] == "follow-up-2" and check(root)[0] == []
    # ... also once the plan it continues has left the live index
    command(root, "close", CHANGE, "--as", "superseded", "--note", "由 follow-up-2 接续")
    command(root, "archive", CHANGE)
    write_change(root, "follow-up-4")
    command(root, "add", "follow-up-4")
    assert "continues the direction of scale-ablation" in command(root, "freeze", "follow-up-4", "--decision", DECISIONS,
                                                                  "--same-direction-as", CHANGE)

    # what the commands write is also what the document check requires of a hand-edited index
    page = root / "docs/research/ACTIVE_PLAN.md"
    text = page.read_text(encoding="utf-8")
    page.write_text(text.replace("continues_direction_of: follow-up-2", "continues_direction_of: none"), encoding="utf-8")
    assert "follow-up-3: recorded as continuing an earlier direction, but not which one" in "\n".join(check(root)[0])
    page.write_text(text.replace("direction_change: false\n  continues_direction_of: follow-up-2", "direction_change: true"), encoding="utf-8")
    assert "follow-up-3: a change of direction is frozen without a literature survey or a recorded skip" in "\n".join(check(root)[0])


def test_a_surveyed_direction_freezes_only_with_a_survey_that_passes_and_a_design_that_uses_it(designed):
    root = designed
    freeze = ("freeze", CHANGE, "--decision", DECISIONS + "#设计确认", "--literature", SURVEY)
    assert "write the survey first" in command(root, *freeze, expect=1)
    write_literature(root, survey_text(changed(**{"被默认但未检验的前提": None})))
    out = command(root, *freeze, expect=1)
    assert "the survey does not pass the literature gate yet" in out and "premises taken for granted: no row answers it" in out
    write_literature(root)
    assert "design.md does not link 2026-01-04-scaling.md" in command(root, *freeze, expect=1)
    design = root / "openspec/changes" / CHANGE / "design.md"
    design.write_text(design.read_text(encoding="utf-8") + f"\n## 先例\n\n见[综述](../../../{SURVEY})：同种子配对沿用甲；高维切片因乙加入。\n",
                      encoding="utf-8")
    out = command(root, *freeze)
    assert f"a change of direction, surveyed in {SURVEY}" in out and "survey: 3 claim card(s) linked, 3 read beyond the abstract" in out
    plan = front(root, "ACTIVE_PLAN")["experiments"][0]
    assert plan["direction_change"] is True and plan["literature_ref"] == SURVEY and check(root)[0] == []
    assert f"文献依据  {SURVEY}" in run_script(root, "scripts/ops/research_context.py").stdout


def test_a_project_that_turned_the_gate_off_is_not_asked(designed):
    root = designed
    profile = root / "docs/research/PROFILE.md"
    profile.write_text(profile.read_text(encoding="utf-8").replace("literature_gate: true", "literature_gate: false"), encoding="utf-8")
    out = command(root, "freeze", CHANGE, "--decision", DECISIONS + "#设计确认")
    assert "frozen (protocol sha256" in out and "direction_change" not in front(root, "ACTIVE_PLAN")["experiments"][0]
    assert "方向的文献依据" not in run_script(root, "scripts/ops/research_context.py").stdout
    direction = root / "docs/research/DIRECTION.md"
    direction.write_text(direction.read_text(encoding="utf-8") + "\n路线 A 暂缓。\n", encoding="utf-8")
    assert "DIRECTION: the page is recorded as it stands" in command(root, "direction")
    assert check(root)[0] == []


def test_a_change_to_the_direction_page_is_declared_before_the_documents_check_again(designed):
    root = designed
    page = root / "docs/research/DIRECTION.md"
    declared = front(root, "DIRECTION")
    assert declared["literature_ref"] == "none" and declared["direction_sha256"] and check(root)[0] == []

    # a conclusion written from the project's own results alone: the page no longer checks, and the session start says so
    page.write_text(page.read_text(encoding="utf-8").replace("## killed_or_deferred_routes", "## killed_or_deferred_routes\n\n- 路线 A：上周结果不好，放弃。"),
                    encoding="utf-8")
    assert "DIRECTION: the page changed since its literature basis was declared" in "\n".join(check(root)[0])
    pending = run_script(root, "scripts/ops/research_context.py", "--pending")
    assert pending.returncode == 1 and "research_state.py direction" in pending.stdout and "sync 修复" not in pending.stdout
    assert "this project keeps the literature gate" in command(root, "direction", expect=1)
    # nothing was surveyed or skipped before, so there is no earlier direction to continue
    assert "no literature basis is on record for this page yet" in command(root, "direction", "--same-direction", expect=1)
    write_literature(root)
    out = command(root, "direction", "--literature", SURVEY, "--question", "标准化是否改变最近质心分类的准确率")
    assert f"DIRECTION: a change of direction, surveyed in {SURVEY}" in out and "DIRECTION.research_question:" in out
    declared = front(root, "DIRECTION")
    assert declared["literature_ref"] == SURVEY and declared["research_question"] == "标准化是否改变最近质心分类的准确率"
    assert "&id" not in page.read_text(encoding="utf-8") and check(root)[0] == []
    assert f"方向的文献依据  {SURVEY}" in run_script(root, "scripts/ops/research_context.py").stdout

    # from here an edit that leaves the question alone can be declared as the same direction; re-wrapping text needs nothing
    page.write_text(page.read_text(encoding="utf-8").replace("- 路线 A：上周结果不好，放弃。", "- 路线 A：上周结果不好，\n  放弃。"), encoding="utf-8")
    assert check(root)[0] == []
    page.write_text(page.read_text(encoding="utf-8") + "\n补一条开放问题的链接。\n", encoding="utf-8")
    assert check(root)[0] != []
    assert f"declared as the same direction as before (surveyed in {SURVEY})" in command(root, "direction", "--same-direction")
    assert check(root)[0] == []
    # ... but a new research question is a change of direction, whoever typed it
    out = command(root, "direction", "--same-direction", "--question", "换一个任务：回归", expect=1)
    assert "the research question or the paper position changed since the last declaration" in out
    assert front(root, "DIRECTION")["research_question"] == "标准化是否改变最近质心分类的准确率"
    text = page.read_text(encoding="utf-8")
    page.write_text(text.replace("research_question: 标准化是否改变最近质心分类的准确率", "research_question: 换一个任务：回归"), encoding="utf-8")
    assert "the research question or the paper position changed" in command(root, "direction", "--same-direction", expect=1)
    out = command(root, "direction", "--literature-skipped", DECISIONS + "#跳过文献")
    assert "a change of direction without a literature survey, by the user's decision" in out
    declared = front(root, "DIRECTION")
    assert declared["literature_ref"] == "none" and declared["literature_skip_ref"] == DECISIONS + "#跳过文献" and check(root)[0] == []

    # a plan can continue the direction the page states, and inherits what the page rests on
    out = command(root, "freeze", CHANGE, "--decision", DECISIONS + "#设计确认", "--same-direction-as", "DIRECTION")
    assert "continues the direction of DIRECTION, which has no literature survey" in out
    page.write_text(page.read_text(encoding="utf-8") + "\n又改了一行。\n", encoding="utf-8")
    write_change(root, "next-plan")
    command(root, "add", "next-plan")
    out = command(root, "freeze", "next-plan", "--decision", DECISIONS, "--same-direction-as", "DIRECTION", expect=1)
    assert "the direction page changed since its literature basis was declared" in out

    # moving old prose aside is not a change of direction
    command(root, "direction", "--same-direction")
    command(root, "rotate", "DIRECTION")
    assert check(root)[0] == [] and front(root, "DIRECTION")["literature_skip_ref"] == DECISIONS + "#跳过文献"
    git(root, "add", "-A")
    git(root, "commit", "-qm", "direction")
