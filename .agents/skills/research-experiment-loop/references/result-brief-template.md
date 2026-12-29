# 实验简报模板

实验完成后向用户汇总时，按以下顺序，避免把解释写成观察：

```markdown
# 实验简报：<experiment_id>

- 状态：completed | invalid | inconclusive | superseded
- OpenSpec：<change-id>
- run：<run_id>；commit/config/data/env：<links or values>
- 协议：<frozen proposal/design>

## 一句话判决
<是否支持预注册主判决；若不是 supported，明确是 bounded/refuted/inconclusive/invalid>

## Observed
- <带数字和证据路径的直接观察>

## Inferred
- <证据能支持的机制或方法解释>
- <设计中需要控制的替代解释是否被排除；标“已知、暂不控制”的不在这里展开>

## Reproducibility review
- 完整性：<行数、键、唯一性、metadata、日志>
- 语义：<协议和代码是否一致，已知 bug/修正>
- 可复现性：<身份字段、环境、seed、恢复情况>
- 复现等级/判定：<R0/R1/R2/R3；passed/partial/failed/not_recomputed>
- 重算证据：<实际命令、输入/输出 hash、对比文件、冻结容差与实际差值>
- 源码恢复：<基准 commit、dirty snapshot 路径/hash，含相关未跟踪源码>
- 限制：<invalid/inconclusive/范围边界>

## 对方向的影响
- 支持、推广、收窄、否定或暂停哪个 claim/路线；链接 CLAIM/ADR。

## Planned
- 唯一下一步：优先提出一个更大胆的新假设或推广方向（换模型、换任务、加大干预强度）；只有结果 invalid 或主判决不清时，才回到修补或收窄范围。不要同时列多个未排序 TODO。
```

方向影响按五种动作之一写：`retain`（保留路线）、`extend`（推广到新的模型、任务或更强的主张）、`narrow`（收窄范围）、`kill`（停止并留负结果）、`reopen`（只有新证据足以推翻旧判决才重开）。结果支持主判决时，优先考虑 `extend`。若结果 invalid，方向通常不变，只修复协议/实现并重新注册 run。
