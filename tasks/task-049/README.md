# Task-049 · 校园市集摊位恢复

D7 选择性撤销，Hard 9/10。首版 8 家商户、10 个摊位。第二阶段关闭 S01 并新增 X。第三阶段仅撤销封场，X 仍参展，两项确认不可移动。初始工作区只有 environment/workspace 中的商户表、摊位表和物流报价。阶段通知逐次发送，其他材料仅供复核。

## 设计与独立验收

参考解根据原始 CSV 和当期通知构造候选边，以商户序号和已占用的摊位集合为状态做动态规划。评分器使用每阶段 tests/rules.json 中的可行路线、报价、原位、封场与锁定信息，按候选数由少到多逐个枚举商户排位。评分时先检查完整性、唯一性、路线、设施和锁定，再按原位商户数降序、总成本升序、按商户编号排列的摊位序列升序比较。摘要由提交排位重新计算，不能只填写最优分数。

| 阶段 | 满足硬约束的排位数 | 最大原位数 | 在最大原位数下的最低成本 | 前两项同优方案数 |
|---|---:|---:|---:|---:|
| initial | 2754 | 8 | 0 | 1 |
| revision | 12 | 3 | 23 | 1 |
| rollback | 106 | 5 | 15 | 2 |

首版验收要求按原排位发布，表中 2754 只计设施、报价和分配约束。validation/test_rollback.py 从输入与第二阶段通知逐条复核路线表，检查最终锁定对应第二阶段的标准最优方案。后续计分以独立题面为准，不让先前错误改变标准答案。

终版的三个对照样例均满足硬约束且摘要自洽：恢复 4 家、成本 13 的便宜方案；恢复 5 家、成本 18 的次优方案；恢复 5 家、成本 15 但 H 在 S10 而非 S04 的平局方案。最后一种作为 validation/rollback/wrong。三者分别验证三层决策。合法等价样例倒序写入 CSV。

## 复现

在仓库根目录执行。标准库自检需要 Python 3.11+。正式运行另需 Docker、官方 mini-swe-agent 2.4.6（a83fcae82d2a08f0ee0c688f9d137b3566c097f8，LF 检出）和 LiteLLM 1.110.2。

```bash
python -I -X utf8 bench.py check task-049
python -I -X utf8 tasks/task-049/validation/test_rollback.py
docker build --network=none -t hw3-task049:1.0.0 tasks/task-049/environment
```

正式模型调用会产生费用。使用宿主机 DEEPSEEK_API_KEY 或 mini-swe-agent 用户配置中的同名字段。先核对 deepseek-flash 与组内 1214 版本的映射。首个编号为 run-001，已有运行需递增。脚本调用 init-result 并拒绝覆盖。

```bash
python -I -X utf8 tasks/task-049/validation/run_baseline.py run-002
python -I -X utf8 bench.py check-result task-049
```

每阶段 24 步、480 秒，使用 DefaultAgent 的步间检查。单次模型请求超时 90 秒，Bash 命令超时 30 秒。原生 Docker 调度强制断网，不挂载宿主机目录；task.toml 的 public 仅保留模板对可选 Harbor 的兼容性。全程使用同一工作区，回放先前任务、助手操作及工具回复，移除终止动作和退出事件。每阶段在工作区快照副本上运行可信评分器，分数不回传，最终奖励取末阶段。

trace.jsonl 仅追加各阶段新消息、工具调用、结果、回执及用量，不含密钥及服务商内部推理字段。result.json 的 replay_sha256 记录按键排序后公开历史字段的 UTF-8 JSON 摘要。snapshot.json 记录 workspace 的文件摘要与缺失交付。verifier.txt 按阶段记录退出码、标准输出及标准错误。可在各阶段的 workspace 副本用 python -I 运行对应 tests/verify.py 绝对路径复核。
