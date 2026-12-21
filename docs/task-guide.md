# 作业三 · 统一提交规范 v1

每位组员提交两部分，一道题一个 tasks/task-NNN，每次尝试一个 results/task-NNN/run-NNN。只提交自己负责的目录，不用合并 CSV。协调人负责进度表及最终汇总。可用自己的 Runner，Harbor 可选。

[第一道双阶段题](../tasks/task-029/) · [结果填写](results.md) · [Harbor 复测](harbor.md)

## 1. 先认领题号

编号公式为 (i − 1) × 7 + j。i 为主方向编号，j 为方向内序号，均从 1 到 7。题号用三位数字，辅助标签不影响编号。每个方向由负责人分配本方向的序号，同一方向多人协作时先核对 [进度表](../reviews/tracker.csv)。任务、分支、结果目录均使用同一编号。run-001 在各题内独立编号。

| 方向 | 题号 |
|---|---|
| D1 新增约束 | 001–007 |
| D2 约束替换 | 008–014 |
| D3 局部例外 | 015–021 |
| D4 隐式约束 | 022–028 |
| D5 跨产物传播 | 029–035 |
| D6 冲突优先级 | 036–042 |
| D7 选择性撤销 | 043–049 |
| 小组补题 | 050 |

推荐用 python3 bench.py new D5 2 生成 task-030。兼容直接输入三位编号。050 由小组协调后用 new 050 创建并手填实际类别。旧 D5 样题已从 001 迁到 029，旧分支先同步 main 再出题。以下以 D1 第二题为例。安装 Python 3.11+。

```bash
git switch main
git pull --ff-only
git switch -c task/002
python3 bench.py new D1 2
```

## 2. 提交以下目录

```text
tasks/task-002/
  task.toml
  environment/Dockerfile
  environment/workspace/       初始文件
  steps/initial/
    instruction.md
    solution/solve.sh
    solution/solve.py
    tests/test.sh
    tests/verify.py
  steps/revision/              同上，仅在初次交付后公布变更
  validation/
    metadata.json
    initial/valid/             等价正确产物
    initial/wrong/             典型错误产物
    revision/valid/
    revision/wrong/
results/task-002/run-001/
  config.json
  result.json
  trace.jsonl                  全阶段轨迹，可改用原生格式
  verifier.txt                 每阶段评分依据
  initial/snapshot.json        初始交付快照或归档索引
  revision/snapshot.json       修订交付快照或归档索引
```

- task.toml 使用 hw3/task-002 和三段版本号。至少两阶段，按 [[steps]] 顺序执行。可增设第三阶段，补齐相同目录和预算。使用 final 汇总，保留每阶段成绩。默认不设提前停止门槛。
- 每人自行决定每阶段时间、最大步数、资源、网络及依赖。时间写在对应 steps.agent.timeout_sec，步数写在 metadata.json 的 budgets 下，明确无步数上限可填 unlimited。模板数值仅为示例，正式运行前锁定。Harbor 的调度配置还须落实步数限制，元数据不会自动执行。
- metadata.json 填作者、类别、能力、来源及授权。审核人可先留空，最终由其他成员独立复核。主类别选 D1 新增、D2 替换、D3 局部例外、D4 隐式约束、D5 跨产物传播、D6 冲突优先级、D7 选择性撤销。
- 题面提供可判断的目标和约束依据，禁止提前泄露后续变化。各步参考解从当前目录执行。评分只依赖当前工作区及本步 tests/。通过退出 0，答案错误退出 1，评分异常退出 2。诊断走 stdout，stderr 视作异常。非 Python 实现可用 Python 入口调起。
- valid 和 wrong 为相对初始资源的完整交付文件，不要求重复存放初始输入。推荐用遗漏旧规则或漏改一份产物作为错误样例。Git 占位 .gitkeep 可在加入材料后移除。

### 难度标注

按 [统一基线及五维难度量表](baseline.md) 填写 difficulty_scores 的五项整数分数，difficulty 取 easy（0–3）、medium（4–7）、hard（8–10）。正式运行前标注，分布由各方向自定。domain 和 secondary_categories 可补充领域与辅助标签。

## 3. 自测、运行、提交

```bash
python3 bench.py check task-002
git add tasks/task-002
git commit -m "Add task 002"
git rev-parse HEAD
# 按运行指南执行，保存上面题目提交号、各阶段快照和完整轨迹
python3 bench.py init-result task-002 run-001
# 填写配置、记录、证据
python3 bench.py check-result task-002
git add results/task-002
git diff --cached --stat
git commit -m "Record task 002 baseline"
git push -u origin task/002
```

提交 PR，请另一位组员复核。check 会连续执行各步参考解，另用干净初始目录验证等价解、错误解和空交付。单脚本本地自检限时 60 秒，与 Agent 预算无关。自检不提供安全隔离。复核时独立检查题意、输入、评分错误、关联产物与轨迹，影响判定的修订需递增版本并复测。

交叉审核按[统一流程](peer-review.md)执行，每题每轮独立记录，可批量提交审核 PR。
