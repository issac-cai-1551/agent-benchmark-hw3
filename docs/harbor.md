# Harbor 可选复测

在 Linux 或 WSL 准备 Docker 和 Harbor 0.25.0。建议单独使用 Python 3.12 虚拟环境。

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install harbor==0.25.0
harbor run -p tasks/task-029 -a oracle --jobs-dir runs
harbor run -p tasks/task-029 -a nop --jobs-dir runs
```

期望 Oracle 得 1，Nop 得 0，且两者 exception_info 为空。这两项仅验证任务和评分器，不计入模型成绩。正式复测换用 tasks/task-029 和指定 Agent、模型。评分入口写 /logs/verifier/reward.txt，异常不生成正常奖励。

本机 Harbor 0.25.0 的 Docker 后端拒绝 no-network，模板显式使用 public，容器可联网。正式实验必须记录实际权限。需要断网时选择能执行网络策略的环境并验证，不能仅修改配置声明。

## 从 Harbor 导入

```bash
python3 bench.py import-harbor task-029 run-001 runs/JOB/TRIAL
```

最后一个参数指向包含单次 Trial 的 result.json 的目录，不能用整个 Job。命令提取可用的 Agent、模型、用量和二元奖励，异常时留空待人工判定。任务版本默认取本地当前版本，请按实际运行提交核对。导入不会复制未经脱敏的配置或原始日志，需自行附证据并完成 [结果检查](results.md)。

双阶段题须核对 trial 的 step_results。参考解各步预期为 1，空交付各步预期为 0。切换阶段时需实际留存交付快照并核实上下文延续方式，import-harbor 只导入成绩，不能替代证据收集。
