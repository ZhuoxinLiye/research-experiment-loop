## 1. 运行前检查

- [ ] 1.1 `python3 scripts/ops/research_run_support.py init` 成功创建运行身份（计划已冻结且已授权）
- [ ] 1.2 `python3 src/toy_experiment.py --run <运行目录> --preflight` 通过：2 个种子共 8 行，键唯一，同一种子两种条件的标签相同

## 2. 运行

- [ ] 2.1 `python3 src/toy_experiment.py --run <运行目录>` 完成：80 行，完整性检查通过，写出 `summary.json`

## 3. 复核

- [ ] 3.1 `python3 src/recompute.py --run <运行目录>` 从 `predictions.jsonl` 独立重算主要指标，记录命令、输入摘要与差值
- [ ] 3.2 对照协议核对实现：标准化只用训练集统计量；判定分支与预注册一致
- [ ] 3.3 写出运行报告，更新主张表和当前状态
