# Agent Benchmark · 作业三

小组共建 50 道原创、可验证的 Agent 任务。目前处于样题阶段，正式题目 0 道。example 仅演示数据任务的验收流程，不计入正式结果。主题、分类和基线配置由组会确定。

## 第一次使用

安装 Git 和 Python 3.10+。下列命令在 Linux 下可将 python 换为 python3。示例仅依赖标准库。

```sh
git clone https://github.com/lcdmiku/agent-benchmark-hw3.git
cd agent-benchmark-hw3
python bench.py check
python bench.py summary
```

初始检查应打印四个 OK 和 primary=0/50。check 会在临时目录运行本地代码，临时目录不提供安全隔离。仅运行已审核可信的脚本。

## 每人先做一道样题

1. 组会前各带一条作业一或二的真实错误轨迹，讨论能力缺口、现有题目不足、业务价值和可验证条件。先统一研究问题，再认领题号。公共职责见 [贡献表](CONTRIBUTIONS.md)。
2. 在 [进度表](reviews/tracker.csv) 协调编号、作者、审核人和分类。按 open → draft → reviewed → tested → frozen 更新。修订时递增版本并记录原因和复测编号。
3. 从最新 main 创建分支。以下以 001 为例。

```sh
git switch -c task/001
python bench.py new 001
# 替换所有演示内容、填写元数据，再自测
python bench.py check task-001
git add tasks/task-001 reviews/tracker.csv
git commit -m "Add task 001"
git push -u origin task/001
```

4. 发起 Pull Request，请另一位组员先阅读公开题面并独立判断可解性，再审核私有材料。审核人复跑自测，记录题意歧义、缺失资源、漏判和误判，必要时交第三人复核。每人一道样题通过后批量开发。
5. 合并前运行全量 check。记录每个人的实际贡献。报告参考 [论文提纲](report/outline.md)。

## 题目接口

| 路径 | 约定 |
|---|---|
| metadata.json | 题号、版本、作者、独立审核人、能力、类别、材料来源及许可 |
| public/instruction.md | 明确目标、资源位置、输出、约束及可接受差异 |
| public/ | 只放允许 Agent 看到的材料。正式运行仅复制此目录到干净工作区 |
| private/solve.py | 从工作区运行，生成参考产物 |
| private/verify.py | 从工作区读取产物，成功返回 0，答案错误返回 1，评分异常返回 2 或抛出异常 |
| private/valid/ | 等价正确产物，覆盖到干净工作区后应通过 |
| private/wrong/ | 典型错误产物，覆盖后应失败 |

检查还要求初始工作区直接验收失败。自测每个脚本限时 60 秒，验收脚本用 stdout 输出诊断，stderr 视作异常。需要额外依赖时附锁定版本和环境说明。不同类型任务如需扩展接口，先共同讨论。

## 正式基线与记录

[配置](configs/baseline.json) 是草稿，未接入模型或调度器。按课程通知补齐模型及 Agent 版本、供应商、提示词与配置哈希、权限、环境和预算，保存实际提示词及环境定义。试跑后冻结，默认不加载个人插件。正式运行使用独立沙箱，隔离仓库、参考解、评分器、历史轨迹和密钥。模型结束后由独立进程验收。

- 在 runs/<run_id>/ 保存配置快照、任务输入、工具调用和返回、最终输出、评分日志、耗时和用量。原始日志不进 Git，提交前脱敏并按相对路径随包附上。
- [运行索引](results/records.csv) 每次尝试一行，run_id 唯一。正式版本每题首个有效基线标 primary=1，复测及旧版本标 0。保留所有异常和修订记录，禁止择优。
- PASS、FAIL 和正常预算耗尽的 TIMEOUT 计入有效分母。ENV_ERROR、API_ERROR、VERIFIER_ERROR 和 INVALID_TASK 单列，修复或替换后重测。
- python bench.py summary 计算主记录 PASS 数除以有效主记录数，检查重复和配置混用。未满 50 仅报告已覆盖部分。脚本仅检查证据路径字段，最终由审核人逐条核对归档。
- 禁止提交 API 密钥、个人信息、无权共享的数据及未脱敏的运行记录。
