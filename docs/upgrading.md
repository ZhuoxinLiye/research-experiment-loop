# 升级说明

## 以后怎样升级

在套件的检出目录里更新到新版本，然后对你的项目再运行一次安装：

```bash
python3 install.py --target /path/to/your/project --dry-run   # 先看会改什么
python3 install.py --target /path/to/your/project
```

安装脚本在项目的 `.research-loop/installed.json` 里记录了它写入的每个文件的摘要，据此分四种情况处理。这个文件要提交到你的仓库；没有它，安装脚本无法区分“你改过的文件”和“旧版本的原始文件”。

| 项目里的文件 | 套件里的新版本 | 处理 |
| --- | --- | --- |
| 和上次安装时一样 | 有变化 | 更新 |
| 你改过 | 没有变化 | 保留你的版本 |
| 你改过 | 也有变化 | 保留你的版本，把新版本写在旁边的 `<文件>.suite-new`，由你合并 |
| 不是安装脚本写的，也不是 0.1 的原始文件 | — | 保留你的版本，把套件的版本写在 `<文件>.suite-new` |

合并完成后删除 `.suite-new` 文件。删除它就表示这个文件你已经处理完了：合并了，或者决定保留自己的版本。再运行一次安装，冲突数应为 0；在套件的这个文件再次变化之前，安装脚本不会再提示。套件不再包含的文件只会被列出来，不会被删除。

查看你改过哪些已安装的文件，以及还有哪些在等待合并：

```bash
python3 install.py --target /path/to/your/project --status
```

升级后在项目里运行：

```bash
python3 scripts/ops/research_init.py selfcheck
python3 scripts/ops/check_research_docs.py
```

如果校验报告配置字段缺失或取值无效，按 `research-init` 技能重新运行初始化。

## 从 0.1 升级

0.1 没有安装脚本，文件是手工复制的。差别如下。

**目录**

- 0.1 把 `grilling`、`grill-with-docs`、`domain-modeling` 三个技能直接放在 `.claude/skills/`。现在所有技能都在 `.agents/skills/`，`.claude/skills/` 里是指向它们的链接。升级前把 `.claude/skills/` 下这三个目录删除或改名，否则安装脚本会保留它们并报告冲突，Claude Code 读到的仍是旧版本。
- 其余 0.1 的技能和 `scripts/ops/validate_research_loop.py` 路径不变。安装脚本带有 0.1 每个文件的摘要（`release-hashes.json`）：没有改过的文件会被认出来并直接更新；你改过的保留你的版本，新版本写在旁边的 `.suite-new`。

**新增的要求**

- `docs/research/ARCHIVE.md` 现在是必需的：其中有分别以 `experiments:` 和 `runs:` 开头的两个 YAML 代码块。运行初始化会创建一份空的。
- 校验入口从 `scripts/ops/validate_research_loop.py --require-openspec` 变为 `scripts/ops/check_research_docs.py`。前者仍然可用，后者多检查归档、证据链接和导航。
- 校验脚本要求的技能文件多了文献技能和 `research-init`；安装脚本会装上它们。

**改变的做法**

- 状态页顶部的字段原来由代理手写，现在由命令维护：`scripts/ops/research_state.py`（纳入索引、冻结、授权、完成、归档等）和 `scripts/ops/research_run_support.py`（运行身份、看管启动、检查点）。已有的文档不需要迁移；升级后运行一次 `python3 scripts/ops/research_state.py sync --check` 看各页重复的字段是否一致，去掉 `--check` 即修复。
- 命令第一次改写某一页时，会把顶部 YAML 按统一写法重新输出：内容和字段顺序不变，引号写法会变，所以那一次提交的差异会比较大。顶部 YAML 里的注释不会保留（命令会提示丢了几行），说明性的文字请写在正文里。正文不受影响。
- 会话开头的 `research_context.py` 末尾多了“需要处理”清单。长期手工维护的项目第一次运行时这份清单可能很长（没归档的已结束计划、过长的页面、没进索引的运行）；它们是提示，可以分几次处理。
- 文献关原来只写在技能里，现在在两处落档时核对：冻结设计（`research_state.py freeze`）和改动方向页（`research_state.py direction`）。此前冻结的计划不带这项记录，不受影响。要让新计划声明“沿用原方向”，先给现在的方向声明一次文献依据：`research_state.py direction --literature <已有的综述>`，或者由你决定跳过并记录（`--literature-skipped <文件#锚点>`）；之后新计划用 `--same-direction-as DIRECTION`。已有的综述要补上“对本方向的检验”一节才能通过 `scripts/literature/check_synthesis.py`。
- 旧项目的方向页没有“文献依据声明”，在第一次运行 `research_state.py direction` 之前不受这项检查约束。

**不变的**

- 五份状态文档原有的字段、计划和运行的状态、协议摘要的算法没有变化。0.1 的登记、manifest 和冻结记录继续有效。
- 没有 `PROFILE.md` 的项目按原来的做法处理（见[项目配置参考](profile.md)的“没有配置文件的项目”），所以可以先升级文件，之后再初始化。

**建议的步骤**

1. 提交或备份当前工作区。
2. 删除或改名 `.claude/skills/` 下的 `grilling`、`grill-with-docs`、`domain-modeling`。
3. 运行安装脚本，处理 `.suite-new`。
4. 运行 `python3 scripts/ops/research_init.py apply --defaults --set mode=adopt`，或者通过 `research-init` 技能逐项确认。已有的状态文档不会被覆盖。
5. 运行 `python3 scripts/ops/check_research_docs.py`，按报告补齐。
6. 运行 `python3 scripts/ops/research_context.py --pending`，看有哪些遗留事项；按上面“改变的做法”决定何时处理。

## 卸载

`.research-loop/installed.json` 的 `files` 列出了安装脚本写入的全部文件，加上 `.claude/skills/` 下的链接。删除它们即可；其中你改过的文件可以先用 `--status` 查出来，决定是否保留。`docs/research/`、`openspec/`、`experiment_logs/` 是你的研究记录，不属于套件，不要一并删除。`AGENTS.md` 里由套件管理的一段在 `research-loop:start` 和 `research-loop:end` 两个标记之间。
