# Agent Benchmark · 作业三

每位组员提交自己的题目和脱敏运行记录。可以沿用已有 Agent CLI、Python 调度脚本或 Harbor。统一使用同一份题面、初始文件和评分器。正式基线的模型、权限和预算按课程通知及组内配置执行。

## 组员快速开始

需要 Python 3.11+，本地工具只用标准库。Windows 可把 python3 换成 python。仅在可信环境运行已审核的题目代码，临时目录不提供安全隔离。

```bash
git clone https://github.com/lcdmiku/agent-benchmark-hw3.git
cd agent-benchmark-hw3
python3 bench.py check
python3 bench.py summary
```

**先读 [统一提交规范 v1](docs/task-guide.md)**。正式题目至少两个阶段，首道 [D5 会场改场](tasks/task-029/) 已占用 029。旧 example 只演示单阶段评分，不作为提交模板。新题用 python3 bench.py new D1 2 创建，编号以进度表为准。

每位组员维护自己的 tasks/task-NNN/ 与 results/task-NNN/run-NNN/，提交 PR 交叉审核。运行方式自选，按题设置预算。正式基线的公共条件由组会确定。

| 工作 | 入口 |
|---|---|
| 编写任务和测试 | [出题指南](docs/task-guide.md) |
| 使用自己的方式运行并记录 | [运行与提交指南](docs/results.md) |
| 可选的容器复测 | [Harbor 指南](docs/harbor.md) |
| 统一实验条件 | [配置草稿](configs/baseline.json) |
| 分工与交付 | [贡献表](CONTRIBUTIONS.md) · [报告提纲](report/outline.md) |

维护者使用 python3 bench.py check 检查示例和全部正式题，python3 -m unittest discover -s tests 运行工具测试，python3 bench.py summary 按配置汇总。课程模型和正式预算尚未确定。
