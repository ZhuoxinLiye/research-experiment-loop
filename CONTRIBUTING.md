# Contributing / 参与贡献

## 运行测试 · Running the tests

```bash
python3 -m pytest tests
```

需要 Python 3.10+、PyYAML、pytest 和 Git。文献工具的测试另需 `beautifulsoup4`、`lxml` 和 `pdftotext`，缺少时相应测试会跳过。测试不访问网络，只在临时目录里写文件。

Requires Python 3.10+, PyYAML, pytest and Git. The literature tests also need `beautifulsoup4`, `lxml` and `pdftotext` and are skipped without them. No test touches the network; all of them write only to temporary directories.

## 改动时请保持 · Please keep

- **规则要么有检查，要么如实标注。** 新增一条能表达成文件关系的规则时，同时加上脚本检查和测试，并在 `docs/design-principles.md` 的对照表里加一行；写不成检查的，列入“只靠技能约束的规则”。
  A new rule either comes with a script check, a test and a row in the table in `docs/design-principles.md`, or is listed there as enforced by skill text only.
- **技能不写项目细节。** 不出现个人路径、用户名、主机名、内部代号或某个项目的实验结果。项目之间的差别放进配置（`scripts/ops/research_profile.py`）。`tests/test_release_hygiene.py` 会检查一部分。
  No personal paths, user names, host names, internal code names or one project's results in the skills; project differences belong in the profile.
- **技能里的链接和脚本路径必须存在。** 测试会检查技能和文档里的相对链接，以及提到的 `scripts/...` 路径。
  Relative links and `scripts/...` paths mentioned in skills and docs must exist; the tests check them.
- **脚本只依赖标准库和 PyYAML。** `fetch_paper.py` 另外使用 `bs4` 和 `lxml`。
  Scripts depend on the standard library and PyYAML only; `fetch_paper.py` additionally uses `bs4` and `lxml`.
- **不删除别人的记录。** 任何脚本都不应移动、改名或删除项目里的研究记录和结果。
  No script moves, renames or deletes a project's research records or results.
- **版本号** 在 `VERSION` 和 `scripts/ops/research_profile.py` 的 `SUITE_VERSION` 两处，测试要求二者相同。
  The version lives in `VERSION` and in `SUITE_VERSION` in `scripts/ops/research_profile.py`; a test keeps them equal.

## 技能的写法 · Writing skills

技能正文是中文，写给代理看，也要让用户看得懂：先写要做什么，再写不得做什么；规则后面跟一句它防的是什么。面向用户的表达规则以 `research-grill` 技能的“面向用户的表达”一节为准，其他技能只引用，不复制。

Skill text is Chinese. State what to do before what not to do, and follow a rule with what it prevents. The rules for talking to the user live in one place, the "面向用户的表达" section of `research-grill`; other skills link to it.
