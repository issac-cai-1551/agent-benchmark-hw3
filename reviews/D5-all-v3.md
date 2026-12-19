# D5 三道 Hard 题的 v3.0.0 正式实验

[033、034 v3.0.1 复评](D5-301.md) · [034 自主纠错案例](D5-034-case.md)

## 035 先修订验收，再复评

在 [de239b5](https://github.com/lcdmiku/agent-benchmark-hw3/tree/de239b5) 固定增强验收器。保留原 035 run-004 模型提交和评分文件。使用上一阶段只读快照重新验收五个阶段，逐项判定、输入输出 Token、调用次数、题面和快照哈希均与原记录一致。[复评输出](d5-035-regrade-v3.txt) 中 official 0 表示通过、1 表示拒绝。原提交通过，五个故障副本和额外的全放行对照均被拒绝。

|原漏判|新增辨别条件|
|---|---|
|同一批次只认首条|同租户低序在前、最大序号居中、多租户交错|
|桥接无法撤销|部署版本不变，桥接从 true 变为 false，恢复限制|
|权限不变就不保存序号|整批无可见变化，后续投递介于新旧序号之间的迟到事件|
|重写只读输入|每次调用后核对所有已投递的文件、策略与发布历史|
|强制关闭审计功能仍放行|七特性阶段覆盖 3 环境 × 128 禁用集合 × 4 角色 × 6 动作，共 9,216 次访问决策|

035 的模型没有重跑。故障注入脚本针对原始模型交付中的实现位置，正式验收按行为检查。24 批固定种子回放在独立复核脚本执行，不参与正式分数。此前的版本说明见 [035 首次 v3 运行](D5-v3.md)。

## 034 跨期账务与冲销

[冻结提交 605a114](https://github.com/lcdmiku/agent-benchmark-hw3/tree/605a114/tasks/task-034)。保留建库与税改，close 阶段新增真实 SQLite 流水与查询入口。settle 在原账本上接收渠道补单。已结账顺序固定，新批次仅在批内排序，拒绝事件也参与幂等去重。跨单冲销无效。有效退款量决定累计入账额，冲销时也按前后累计金额之差记账。

例如 105 号原单有 20 件、17,136 分。冲销 e3 后从 20 件变成 6 件，应从 17,136 分降至 5,140 分。本次记 -11,996 分，与直接取反当时的 11,995 分相差 1 分。验收对照不可变归档、历史行、后续查询、逐笔流水和余额，并在新进程重复投递。
[阶段轨迹](../results/task-034/run-005/trace.jsonl) · [判定](../results/task-034/run-005/verifier.txt) · [最终工作区](../results/task-034/run-005/settle/workspace)

## 033 工单同步与断点恢复

[冻结提交 ce99a85](https://github.com/lcdmiku/agent-benchmark-hw3/tree/ce99a85/tasks/task-033)。保留原始服务与协议升级。compat 阶段把旧客户端导出的前五条工单落入 SQLite，生成通知及检查点。resume 开始前由阶段脚本提交第 6 条及通知，保留确认位置 5，模拟下游已成功但回执丢失。新来件顺序为 10、7、8、6、8。变更 8 更新历史工单，10 应留待缺口 9 补齐。独立审计表观察真实通知写入，检查点、工单内容、导出及报告须同步。后续测试跨进程补齐多个缺口并重放历史来件。
[阶段轨迹](../results/task-033/run-004/trace.jsonl) · [判定](../results/task-033/run-004/verifier.txt) · [最终工作区](../results/task-033/run-004/resume/workspace)

## 结果与限制

|题号|版本|记录|阶段分|调用数|输入 Token|输出 Token|Agent 秒数|
|---|---|---|---|---:|---:|---:|---:|
|033|2.0.0|[run-003](../results/task-033/run-003/result.json)|1 → 1 → 1|21|936,939|89,598|473.220|
|033|3.0.0|[run-004](../results/task-033/run-004/result.json)|1 → 1 → 1 → 1|31|1,819,554|116,598|691.312|
|034|2.0.0|[run-003](../results/task-034/run-003/result.json)|1 → 1 → 1|17|429,126|46,041|247.750|
|034|3.0.0|[run-005](../results/task-034/run-005/result.json)|1 → 1 → 1 → 1|30|1,593,693|104,919|466.041|
|035|2.0.0|[run-003](../results/task-035/run-003/result.json)|1 → 1 → 1 → 1|35|1,467,477|67,253|327.395|
|035|3.0.0|[run-004](../results/task-035/run-004/result.json)|1 → 1 → 1 → 1 → 1|41|2,687,846|113,734|616.803|

033 新运行一次，034 首次受模型服务异常影响，从头复测一次。mini-swe-agent 2.4.6、百炼 deepseek-v4.1-flash-1214、high、bash、历史回放、无插件。模型由宿主调用，任务与独立评分容器断网，评分不反馈给模型。两题新增阶段各 55 步、900 秒，其他阶段沿用此前预算。按最终阶段二元分统计。旧 run-001 至 run-003 保留，033 和 034 各自仅把 run-003 的 primary 设为 false。旧版本须使用相应 Git 快照复核。

034 的 [run-004](../results/task-034/run-004/result.json) 前三阶段通过。settle 完成一次检查工作区的调用后，[日志记录了超时及连接错误](../results/task-034/run-004/api-error.txt)。重试超过阶段预算仍未结束，停止运行进程并保存快照，状态为 API_ERROR，分数与总时长留空。该阶段从框架落盘轨迹恢复了已返回的公开消息，未获得响应的请求无用量数据。中断快照与 close 相比仅增加 incoming/channel.json。按组内异常处理规则排除这次尝试。run-005 从头使用相同模型、预算和题目，启动提交 ce99a85 与 605a114 之间 034 题目与运行器无差异。

[独立复评](d5-all-v3-regrade.txt) 逐项核对 030–035 主记录。三道 Hard 题共 13 阶段全部通过。[补充回放](d5-all-v3-replay.txt) 对正式提交的临时副本追加 33 批事件。033 依次确认到 8、13、13、18、23、23，通知写入与检查点一致。034 三批事件完成后各租户净余额均归零，重复导入没有产生额外流水。035 固定种子 35004 的 24 批回放也逐批重投。补充结果不改变正式分数。

034 的 [run-005 轨迹第 57–63 行](../results/task-034/run-005/trace.jsonl#L57-L63) 记录了自测纠错。第 57 行 b3 和 b5 都指向 c2，第二次冲销按规则应被拒绝，模型却预期成功。第 59 行回看实现，第 61 行将 b5 的目标改成新退款 b1，重新在临时副本通过测试后才导入正式账本。该次断言失败来自自测输入与预期不一致。

全仓自检包含 88 项样例检查和 37 个自动化测试。统计含 20 次记录（19 次通过、1 次 API_ERROR），仅 7 道 D5 题目当前有效主记录进入汇总，不能代表全组 50 道题的结果。

[Harbor 0.25.0 记录](d5-harbor-all-v3.json) 覆盖 D5 七题 21 阶段，参考解各阶段均为 1，空提交均为 0。Harbor 同容器跨阶段历史由 /tmp 暂存，正式实验使用独立只读快照。每版本每题一次，开销变化受阶段数、服务延迟和采样影响，不能据此估计重复成功率。当前主要测试串行批次、受控中断和重启，不覆盖并发写入或任意时刻进程崩溃。仍需其他组员独立交叉审核。

## 复核方法

在 Linux/WSL 仓库根目录使用 Docker。先查看统计，再在只读、断网环境复评。完整测试包含多次新进程调用，可能耗时数分钟。

```bash
python3 bench.py summary
docker run --rm --network none --read-only --tmpfs /tmp:size=256m \
  --cap-drop ALL --security-opt no-new-privileges --memory 1g --pids-limit 128 \
  -v "$PWD/tasks:/src/tasks:ro" -v "$PWD/results:/src/results:ro" \
  -v "$PWD/scripts:/src/scripts:ro" -w /src python:3.12-slim-bookworm \
  sh -ec 'python scripts/audit_d5.py && python scripts/probe_035_v3.py && python scripts/replay_d5_v3.py'
```

任务自检可在上述 Docker 命令中另挂载 bench.py、configs、tests、templates、example 后运行 `python bench.py check` 和 `D5_LOOPBACK_TEST=1 python -m unittest discover -s tests`。对原模型有额外诊断需求时，可为 replay_d5_v3.py 指定 `--only 033`、`--only 034` 或 `--only 035`。使用 `--fixtures` 时检查作者样例，不代表正式成绩。需要重新调用模型时，按 [D5 环境说明](D5.md) 安装依赖并配置百炼凭据，使用新编号，如 `python3 scripts/run_d5_task.py task-034 run-005 --build`，不会覆盖当前主记录。
