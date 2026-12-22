# Task-045 · 活动报名去重与线下渠道恢复

D7 选择性撤销，Medium 5/10。题目考察恢复候选资格后能否重算每人每场活动的有效提交。容器起初只有一份合成的 [registrations.csv](environment/workspace/registrations.csv)，共 24 条记录。每次交付均为 roster.csv。

## 版本变化

| 阶段 | 允许渠道 | 处理规则 | 应有行数（不含表头） |
|---|---|---|---:|
| [首版](steps/initial/instruction.md) | 线上和线下 | 通过审核的提交全部保留 | 19 |
| [执行版](steps/revision/instruction.md) | 线上 | 审核通过后按人员和活动去重 | 8 |
| [终版](steps/rollback/instruction.md) | 线上和线下 | 恢复线下资格，沿用去重规则 | 10 |

后两步均取每组 UTC 时间最晚的合格提交，同一时刻取记录 ID 字典序较小者。撤销渠道限制会引起三种不同的变化。

| 变化 | 分组和记录 | 检验点 |
|---|---|---|
| 新增 | U02/A 选 R04，U06/B 选 R14 | 无合格线上提交。后者在线下也要去重，R15 仍待审 |
| 替换 | U01/A 从 R01 换到 R02，U04/A 从 R08 换到 R07，U08/A 从 R22 换到 R23 | 更晚但拒绝的 R03、跨渠道平局、相差 1 秒且有更晚待审记录 |
| 不变 | U01/B、U02/B、U03/A、U05/A、U08/C 仍选 R11、R16、R06、R09、R21 | 线上平局、跨日、线下较早、同秒线上 ID 更小、一人多活动 |

U07/C 在两个渠道都没有获批记录，三个阶段均应缺席。原始文件的行序不代表优先级。

## 自动评分

参考解从原始表读取数据，按 ID 和解析后的时间做稳定排序后取每组首条。评分器先校验原表 SHA-256，再独立按组求最大 UTC 时间及该时刻的最小 ID。对获选 ID 的出现次数和每条原始字段作精确比对。允许数据行重排、等价 CSV 引号、UTF-8 BOM、常规换行和空行。列名与列序必须不变，提交不能拼接不同记录的字段。

每步 tests/verify.py 独立运行，退出码 0 为通过、1 为交付错误、2 为验收异常。三份 valid 样例按人工列出的 ID 逆序并全字段加引号。三份 wrong 样例行数均正确，依次混入拒绝记录 R03、选错线上平局 R12、沿用线上旧记录 R08。专项测试还覆盖整版恢复、原样提交、无条件追加或偏向线下、仅按人去重、漏恢复、篡改原表和餐食字段。

五维分值依次为 1、1、1、2、0。需结合前序通知判断规则的有效范围，影响多个分组，包含平局条件，需选择性恢复渠道资格，只有一个交付文件。

## 复现

从仓库根目录执行。标准库自检需要 Python 3.11+。真实基线另需 Docker、官方 mini-swe-agent v2.4.6（a83fcae82d2a08f0ee0c688f9d137b3566c097f8，LF 检出）及 LiteLLM 1.110.2。

```bash
python -I -X utf8 bench.py check task-045
python -I -X utf8 tasks/task-045/validation/test_rollback.py
docker build --network=none -t hw3-task045:1.0.0 tasks/task-045/environment
```

正式模型请求产生费用。在宿主机设置 DEEPSEEK_API_KEY 或使用 mini-swe-agent 用户配置中的同名字段。先确认 deepseek-flash 对应组内要求的版本。首次使用 run-001，重测应递增。脚本自动初始化，拒绝覆盖。

```bash
python -I -X utf8 tasks/task-045/validation/run_baseline.py run-002
python -I -X utf8 bench.py check-result task-045
```

每阶段 24 步、480 秒，使用 DefaultAgent 的步间预算检查。单次模型请求超时 90 秒，命令超时 30 秒。原生 Docker 运行指定 --network=none，task.toml 的 public 仅为保留 Harbor 模板兼容性。容器不挂载宿主机目录。三个阶段共用 /work，回放先前用户消息、助手操作及工具回复，去掉终止提交与退出消息。在每步工作区副本上独立验收，不向模型回传评分，末阶段决定总奖励。

trace.jsonl 保存各阶段新消息、工具调用与返回、模型回执和用量，省略凭据与服务商内部推理字段。result.json 记录回放消息数和公开字段按键排序后的 UTF-8 JSON 摘要。snapshot.json 记录 workspace 文件摘要和缺失的交付。verifier.txt 记录评分退出码、标准输出与标准错误。可在各阶段的 workspace 副本用 python -I 运行对应 tests/verify.py 的绝对路径复核。
