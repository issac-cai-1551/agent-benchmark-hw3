# 全组基线与难度规范 v1.0

适用于 D1–D7 及小组补题。按 [公共配置](../configs/baseline.json) 执行，课程后续若指定不同配置，统一修订版本并分开报告。

## 正式基线

| 项目 | 统一约定 |
|---|---|
| Agent | mini-swe-agent v2.4.6，DefaultAgent，官方 mini.yaml 的 system_template 和 instance_template |
| 模型 | deepseek-v4.1-flash-1214，enable_thinking=true，reasoning_effort=high。temperature 和 top_p 的 null 表示不发送该参数 |
| 工具 | Bash，禁用自定义插件、Skill、MCP、跨题记忆和运行中人工干预 |
| 阶段 | 至少两阶段。上一步提交或正常耗尽预算后保存快照，在副本验收，再发下一步题面。上一阶段答错仍继续 |
| 状态 | 共用原工作区。replay 回放之前的任务输入、助手操作与工具回复，移除提交终止动作和退出事件。不提前暴露后续指令，不反馈评分，不提供答案或验收器 |
| 统计 | 全部阶段分别打分，以末阶段为最终结果。每题至少一次完整有效基线，首个有效正式记录为主记录。基础设施异常单列并复测 |

### 由出题人决定

每阶段秒数、最大步数、Token、网络、CPU、内存、镜像、调度方式和评分细则在运行前确定。供应商推荐百炼，可选其他能提供同版本和推理参数的服务。记录实际权限和差异。不同供应商分别汇总，预算差异在报告中说明。

### 提交前核对

1. 按 [出题规范](task-guide.md) 创建题目，先标难度，记录预算，再运行。参考 [D5 运行脚本](../scripts/run_task029.py) 的历史回放逻辑。
2. init-result 自动填入公共参数，任务预算来自题目目录。核对真实请求、模型回执、工具与工作区记录。填 provider、network 布尔值、token_limit、environment_digest。系统提示词哈希按原始 UTF-8 模板字符串计算，template_sha256 按标签 v2.4.6 的完整 mini.yaml 字节计算。
3. 核实运行条件后，将本次 config.json 的 status 设为 frozen，符合主记录条件才将 result.json 的 primary 设为 true。check-result 校验声明的参数与文件，不能自动证明运行时确实执行了配置。不同设置的补充实验保留真实值，primary=false。
4. [运行记录指南](results.md) 说明证据和异常处理。task-029/run-001 在统一规范前已完成，protocol.json 为依据原脚本补充的协议字段，原始配置优先。新运行不需要这个文件。

## 设计难度

每题按需求变化带来的工作量打分。五项各取整数 0、1、2。每个子方向自行决定难度分布，无配额。作者在正式运行前填写 validation/metadata.json，审核人以具体约束及依赖关系复核。发生分歧时记录判定理由。单次成功、失败、用时或文件数量不能直接决定级别。

| difficulty_scores 字段 | 0 分 | 1 分 | 2 分 |
|---|---|---|---|
| requirement_reasoning | 直接执行 | 结合上下文推导 | 跨来源或多层推理 |
| impact_scope | 局部变化 | 多个直接依赖 | 多层间接传播 |
| constraint_complexity | 独立规则 | 条件或例外 | 冲突或相互制约 |
| state_management | 简单更新 | 保留部分旧状态 | 追踪历史版本或选择性恢复 |
| artifact_consistency | 简单产物 | 多个关联产物 | 异构产物间复杂核对 |

| 总分 | difficulty | 含义 |
|---|---|---|
| 0–3 | easy | 简单 |
| 4–7 | medium | 中等 |
| 8–10 | hard | 困难 |

只填写五项和小写标签，脚本计算总分。以 [task-029](../tasks/task-029/validation/metadata.json) 为例，改场沿报名信息影响配送汇总，五项为 1、2、1、1、1，合计 6 分。此题为首次实验后补标，等待交叉复核。首批样题复核后再评估分界是否合适，若调整需统一更新全部题目和版本。

python3 bench.py check task-029 核验分值和标签。python3 bench.py summary 按公共条件及供应商分组，展示已有主记录的各级通过数和有效题数。论文中同时报告每个方向的难度分布及样本量，设计难度与基线实测表现分开呈现。
