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

每位组员维护自己的 tasks/task-NNN/ 与 results/task-NNN/run-NNN/，提交 PR 交叉审核。运行方式自选，按题设置预算。正式运行前阅读 [基线与三级难度规范](docs/baseline.md)，每个方向自主安排难度分布。

| 工作 | 入口 |
|---|---|
| 编写任务和测试 | [出题指南](docs/task-guide.md) |
| 交叉审核与返修 | [审核流程](docs/peer-review.md) · [逐题审核表](templates/peer-review.md) |
| 使用自己的方式运行并记录 | [运行与提交指南](docs/results.md) |
| 可选的容器复测 | [Harbor 指南](docs/harbor.md) |
| D5 题目与正式实验 | [冻结清单及复现步骤](reviews/D5-freeze.md) |
| 小组补题 050 | [题面与服务](tasks/task-050/README.md) · [两版实验与验收复核](reviews/050/README.md) |
| 统一实验条件 | [公共配置 v1.0](configs/baseline.json) |
| 分工与交付 | [贡献表](CONTRIBUTIONS.md) · [报告提纲](report/outline.md) |

维护者使用 python3 bench.py check 检查示例和全部正式题，python3 -m unittest discover -s tests 运行工具测试，python3 bench.py summary 按配置汇总。组内基线采用 mini-swe-agent v2.4.6 和 deepseek-v4.1-flash-1214 high，课程通知优先。
