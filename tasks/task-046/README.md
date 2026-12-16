# Task-046 · 志愿服务积分冲销

D7 选择性撤销，Medium 6/10。任务测试一项已结算的赠分被撤销时，Agent 能否只追加关联冲销，同时保留其他已入账事件，并保证逐户余额与流水一致。以下为出题与复核材料。给 Agent 的初始工作区仅包含 environment/workspace 的两份 CSV。后续活动、兑换和撤销通知逐阶段发送。

## 三次交付

| 阶段 | 业务变更 | 正确流水行数（不含表头） | 核心检查 |
|---|---|---:|---|
| initial | 登记审核通过的服务 | 8 | 排除未通过和待审核记录，期初不重复入账 |
| revision | 赠分、季度奖励、兑换 | 28 | 5 笔赠分、8 笔奖励和 7 笔已确认兑换，先奖励后兑换 |
| rollback | 仅冲销活动赠分 | 33 | 保留前 28 行，新增 5 笔一一对应的反向交易 |

每步的 tests/expected.csv 与 expected.json 独立列出交易和目标余额。评分器校验源文件摘要，按交易编号检查历史字段及入账顺序，再从实际流水逐户核算余额。第三阶段的错误样例将 G01 与 X-G01 一起移除，余额完全正确，但历史已不完整。额外测试覆盖错链、重复冲销、重算奖励、同额普通服务、零额交易等情况。允许等价的 CSV 引号、换行、整数正号和 JSON 键序。

## 复现

在仓库根目录运行。自检要求 Python 3.11+，仅需标准库。正式运行另需 Docker、官方 mini-swe-agent 2.4.6（a83fcae82d2a08f0ee0c688f9d137b3566c097f8，LF 检出）及 LiteLLM 1.110.2。

```bash
python -I -X utf8 bench.py check task-046
python -I -X utf8 tasks/task-046/validation/test_rollback.py
docker build --network=none -t hw3-task046:1.0.0 tasks/task-046/environment
```

真实基线会产生费用。宿主机设置 DEEPSEEK_API_KEY 或使用 mini-swe-agent 用户配置中的同名字段。正式运行前核对 deepseek-flash 别名映射及组内版本。首次运行使用 run-001，已有记录时递增，调度脚本自动初始化并拒绝覆盖。

```bash
python -I -X utf8 tasks/task-046/validation/run_baseline.py run-002
python -I -X utf8 bench.py check-result task-046
```

每阶段限 24 步、480 秒，沿用 DefaultAgent 步间预算检查。单次模型请求超时 90 秒，命令超时 30 秒。原生 Docker 调度使用 --network=none，保留 task.toml 的 public 声明以兼容可选 Harbor 工具。运行时不挂载宿主机目录，三阶段共用同一个 /work。使用官方模板和 Bash，回放之前的输入、动作和工具结果，去掉终止动作和退出事件。在快照副本上验收，不反馈评分，最终奖励取末阶段。

## 复核记录

- trace.jsonl 只保存本阶段新产生的消息、工具返回、公开输出、模型回执与用量，不保存密钥或服务商内部推理字段。result.json 记录回放消息数和公开字段按键排序、以 UTF-8 编码后的 SHA-256。
- 每个阶段的 snapshot.json 记录 workspace 文件摘要和缺失的交付。verifier.txt 每行记录一次验收的退出码、标准输出与标准错误。可在对应 workspace 目录使用 python -I 运行该阶段 tests/verify.py 的绝对路径重新评分。
