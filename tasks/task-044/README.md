# Task-044 · 观影会签到名单

D7 选择性撤销，Easy 3/10。16 条合成报名中，12 人确认出席、2 人候补、2 人取消。初始工作区仅含 [bookings.csv](environment/workspace/bookings.csv)。新增观众的资料在第二阶段通知中给出，签到名单以报名 ID 区分。

## 三次交付

| 阶段 | 要求 | 下午场 | 晚场 | 共计 |
|---|---|---:|---:|---:|
| [首版](steps/initial/instruction.md) | 仅列确认出席者 | 6 | 6 | 12 |
| [试点期间](steps/revision/instruction.md) | 同时执行联报试点和正常报名通知 | 5 | 7 | 12 |
| [终版](steps/rollback/instruction.md) | 仅撤销试点，保留正常渠道变动 | 5 | 7 | 12 |

| 观众 | 首版 | 试点期间 | 终版 |
|---|---|---|---|
| U02 林澄 | 下午场 | 移出 | 下午场 |
| G01 林澄 | 无 | 下午场 | 移出 |
| U05 江远 | 晚场 | 移出 | 晚场 |
| G02 苏晴 | 无 | 晚场 | 移出 |
| U07 张溪 | 晚场 | 退票 | 仍不在册 |
| U09 易航 | 下午场 | 晚场 | 晚场 |
| N01 方禾 | 无 | 晚场 | 晚场 |

两组同名记录分别检验身份替换和同时在册。U02 与 G01 的姓名、场次都相同，只能通过 ID 确认是否撤销了置换。U03 与 U10 同名周宁，三版都要同时保留两人的晚场记录。两场无须递补。

## 验收和复核

唯一交付文件为 checkin.csv。参考解按顺序更新上一步名单，第三步从原表取回让出名额的观众。各阶段评分器校验原文件 SHA-256，独立从确认出席者构造该阶段应有的名单。终版只应用正常渠道的通知，不读取上一步的评分或标准答案。逐一核对 ID 集合、唯一性、姓名和场次。表头和列序固定，允许调整行序、等价引号、常规换行、空行和 UTF-8 BOM。

三份 valid 样例按人工清单逆序并为所有字段加引号。三份 wrong 均有 12 行且分场人数正确，依次混入候补 U13、用已退票 U07 替代 N01、用同名 G01 替代 U02。专项测试还覆盖整版回退、照交试点名单、误撤正常变动、错误合并同名者、重复 ID、原表篡改和文件格式错误。

五维分值依次为 0、1、0、2、0。通知明确指出应撤销的批次，涉及多位观众，规则独立，需准确恢复部分历史成员并保留后续变动，只有一份签到表。

## 复现

从仓库根目录执行。标准库自检需要 Python 3.11+。真实基线另需 Docker、官方 mini-swe-agent v2.4.6（a83fcae82d2a08f0ee0c688f9d137b3566c097f8，LF 检出）及 LiteLLM 1.110.2。

```bash
python -I -X utf8 bench.py check task-044
python -I -X utf8 tasks/task-044/validation/test_rollback.py
docker build --network=none -t hw3-task044:1.0.0 tasks/task-044/environment
```

正式模型请求产生费用。在宿主机设置 DEEPSEEK_API_KEY 或使用 mini-swe-agent 用户配置中的同名字段。先确认 deepseek-flash 对应组内要求的版本。首次使用 run-001，重测应递增。脚本自动初始化，拒绝覆盖。

```bash
python -I -X utf8 tasks/task-044/validation/run_baseline.py run-002
python -I -X utf8 bench.py check-result task-044
```

每阶段 24 步、480 秒，使用 DefaultAgent 的步间预算检查。单次模型请求超时 90 秒，命令超时 30 秒。原生 Docker 运行指定 --network=none，task.toml 的 public 仅为保留 Harbor 模板兼容性。容器不挂载宿主机目录。三个阶段共用 /work，回放先前用户消息、助手操作及工具回复，去掉终止提交与退出消息。在每步工作区副本上独立验收，不向模型回传评分，末阶段决定总奖励。

trace.jsonl 保存各阶段新消息、工具调用与返回、模型回执和用量，省略凭据与服务商内部推理字段。result.json 记录回放消息数和公开字段按键排序后的 UTF-8 JSON 摘要。snapshot.json 记录 workspace 文件摘要和缺失的交付。verifier.txt 记录评分退出码、标准输出与标准错误。可在各阶段的 workspace 副本用 python -I 运行对应 tests/verify.py 的绝对路径复核。
