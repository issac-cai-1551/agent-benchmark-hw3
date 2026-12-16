# 自行运行与提交

1. 从已提交的题目版本开始。在隔离环境的干净工作区只复制 environment/workspace/ 的内容，按 task.toml 顺序逐步发送 steps/阶段名/instruction.md 全文，首次交付前不得提供后续指令。不要将仓库、参考解、验收器、历史轨迹或密钥暴露给 Agent。
2. 使用自己的调度工具，按组内约定执行。保存任务输入、工具调用与返回、最终输出、用量和运行异常。每阶段结束时先冻结产物并在副本上评分，不向 Agent 泄露答案或评分。下一阶段继续使用原工作区，即使前阶段答错也继续。每阶段，在独立可控环境中以交付工作区为当前目录，用 python3 -I 加可信 steps/阶段名/tests/verify.py 的绝对路径评分。记录标准输出、标准错误和退出码。即使没有输出也要记录退出码。stderr 非空或进程崩溃按异常处理。
3. 运行 python3 bench.py init-result task-029 run-001。每次尝试用不同编号，禁止覆盖。使用 Harbor 可改用 [导入命令](harbor.md)。
4. 在 results/task-029/run-001/ 完成下表内容。用 python3 bench.py check-result task-029 验证全部尝试。

| 文件 | 内容 |
|---|---|
| config.json | 填真实模型、Agent 名称和版本、工具、提示词哈希、推理参数、网络、环境和预算。正式配置经组内确认后标 frozen，不适用的项目如实说明 |
| result.json | 填 runner、题目提交 task_commit、实际版本、状态、奖励和 primary。耗时单位秒，未知用量保留 null |
| trace.jsonl | 脱敏原生轨迹，允许其他格式，更新 trace_path 即可 |
| verifier.txt | 评分过程与结果，异常时附错误证据。可改 score_path 指向其他文件 |
| outputs/ | 按题目要求附必要产物，避免提交敏感信息 |

所有路径相对于本次运行目录。大型证据可用含归档位置及 SHA-256 的索引文件，最终提交需附可读取的归档。原始 runs/ 和 *.log 默认被 Git 忽略，脱敏后用 .txt 等文件名，提交前核对 git status。不要上传 API 密钥、个人隐私或未获授权的材料。

| status | reward | 统计 |
|---|---|---|
| PASS | 1 | 正确 |
| FAIL | 0 | 有效失败 |
| TIMEOUT | 0 | 正常环境下耗尽规定预算 |
| ENV_ERROR、API_ERROR、VERIFIER_ERROR、INVALID_TASK | null | 单独记录，排除原因后复测 |

每题当前版本首次满足正式条件的有效运行标 primary=true。试跑、异常、后续重复及旧版本保留 false。修订后更新旧记录并重测。不得择优。运行 summary 查看全部尝试和各配置的主记录通过率。分母为该配置的有效主记录数，不足 50 题需说明覆盖情况。按 Agent、版本、模型、供应商、推理强度、系统提示词哈希、插件与上下文方式分组。各题预算不拆组，分析时另披露权限及资源差异，不能据此认定不同调度器行为完全一致。

工具只检查字段和证据文件存在性，审核人需核对内容真实性、题目提交、运行条件与判定。正式归档前用全新克隆检查所有文件均可获取。

## 多阶段记录

init-result 为每个阶段建立目录，同时生成 result.json 的 stages 和 config.json 的 budgets。按实际运行核对每个阶段的 timeout_sec 和 max_steps，另记网络、依赖环境、工具和 Token 限制。[统一基线](baseline.md) 的 context_mode 固定为 replay（回放历史）。仅补充实验可用 resume（延续会话）或 fresh（新会话并重发先前题面）。三者都保留工作目录。

每阶段填写 name、status、reward、snapshot_path。默认将产物复制到对应阶段目录，在 snapshot.json 写明相对路径、SHA-256 与缺失文件，或提供可访问的脱敏归档索引。无产物时明确记录原因。trace 和 verifier 需要能按阶段定位。不完整的环境异常记录用对应错误状态并附异常证据，不得标为主记录。

总状态和奖励取最后阶段。初次失败后修订成功记录 FAIL → PASS，初次成功后修订失败记录 PASS → FAIL。summary 按有效主记录汇总首末阶段变化。预算由出题人自行设定，正式配置冻结前保留 primary=false。Oracle、Nop、人工参考解和示例均不作为正式模型成绩。
