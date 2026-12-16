# 自行运行与提交

1. 从已提交的题目版本开始。在隔离环境的干净工作区只复制 environment/workspace/ 的内容，发送 instruction.md 全文。不要将仓库、参考解、验收器、历史轨迹或密钥暴露给 Agent。
2. 使用自己的调度工具，按组内约定执行。保存任务输入、工具调用与返回、最终输出、用量和运行异常。结束 Agent 后，在独立可控环境中以交付工作区为当前目录，用 python3 -I 加可信 tests/verify.py 的绝对路径评分。记录标准输出、标准错误和退出码。即使没有输出也要记录退出码。stderr 非空或进程崩溃按异常处理。
3. 运行 python3 bench.py init-result task-001 run-001。每次尝试用不同编号，禁止覆盖。使用 Harbor 可改用 [导入命令](harbor.md)。
4. 在 results/task-001/run-001/ 完成下表内容。用 python3 bench.py check-result task-001 验证全部尝试。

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

每题当前版本首次满足正式条件的有效运行标 primary=true。试跑、异常、后续重复及旧版本保留 false。修订后更新旧记录并重测。不得择优。运行 summary 查看全部尝试和各配置的主记录通过率。分母为该配置的有效主记录数，不足 50 题需说明覆盖情况。配置按 JSON 内容分组，不能据此认定不同调度器行为完全一致。

工具只检查字段和证据文件存在性，审核人需核对内容真实性、题目提交、运行条件与判定。正式归档前用全新克隆检查所有文件均可获取。
