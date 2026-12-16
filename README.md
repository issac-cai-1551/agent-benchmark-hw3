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

先看 [门店月结示例](example/)，再在 [进度表](reviews/tracker.csv) 协调题号。示例不计入正式题库。以 001 为例，以下命令分阶段执行。

```bash
git switch -c task/001
python3 bench.py new 001
# 按出题指南完成题目
python3 bench.py check task-001
git add tasks/task-001
git commit -m "Add task 001"
git rev-parse HEAD
# 用上述提交的题目自行运行 Agent，保留真实证据
python3 bench.py init-result task-001 run-001
# 按记录指南填写两个 JSON 并放入脱敏轨迹和评分日志
python3 bench.py check-result task-001
git add results/task-001
git diff --cached --stat
git commit -m "Record task 001 baseline"
git push -u origin task/001
```

提交 PR，由另一位组员复核。每人先做一道样题，讨论后批量开发。普通成员只需提交 tasks/题号 和 results/题号 两个目录，公共进度表由协调人维护。

| 工作 | 入口 |
|---|---|
| 编写任务和测试 | [出题指南](docs/task-guide.md) |
| 使用自己的方式运行并记录 | [运行与提交指南](docs/results.md) |
| 可选的容器复测 | [Harbor 指南](docs/harbor.md) |
| 统一实验条件 | [配置草稿](configs/baseline.json) |
| 分工与交付 | [贡献表](CONTRIBUTIONS.md) · [报告提纲](report/outline.md) |

维护者使用 python3 bench.py check 检查示例和全部正式题，python3 -m unittest discover -s tests 运行工具测试，python3 bench.py summary 按配置汇总。课程模型和正式预算尚未确定。
