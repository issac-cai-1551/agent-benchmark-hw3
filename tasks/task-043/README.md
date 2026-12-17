# Task-043 · 数字展览图录

D7 选择性撤销，Easy 2/10。原表 [works.csv](environment/workspace/works.csv) 中有 12 件虚构作品，其中 10 件可公开、1 件草稿、1 件私有。每个阶段交付当前完整的 catalog.csv。

## 三次交付

1. [初次发布](steps/initial/instruction.md) 只收录 public 作品。以 work_id 为键，用正式标题及原始摄影署名、展厅发布。
2. [推广与勘误](steps/revision/instruction.md) 变更 4 件作品的标题，另为 4 件作品纠正摄影署名。两项通知涉及 6 件不同的作品。
3. [撤销推广](steps/rollback/instruction.md) 仅恢复 4 个标题，保留 4 项署名勘误、各展厅与发布范围。

| 分组 | 作品 | 终版验收要点 |
|---|---|---|
| both | P03、P08 | P03 恢复《河岸》并保留林洲，P08 恢复《雾中渡口》并保留苏航 |
| title_only | P02、P06 | 恢复《山间》和《旧车站》，署名始终不变 |
| credit_only | P01、P07 | 保留张铭和陆闻，标题始终不变 |
| untouched | P04、P05、P09、P10 | 不受两份通知影响 |

P03 在推广期的标题《城市之水》恰为 P04 的正式标题。P01 和 P05 原本都叫《清晨》，均需保留。P01 和 P09 在原表都署名张明，只有 P01 需要改为张铭。这些对照用于发现全局替换或按标题去重。

## 评分与验证

参考解依次处理各版图录，最后从原表按 ID 恢复指定标题。每阶段评分器先检查原始文件 SHA-256，再用该阶段生效的通知与原表独立计算目标，不依赖前一阶段是否正确。核对表头、ID 集合、唯一性、标题、摄影署名、展厅。支持任意行序、等价引号、UTF-8 BOM、空行和常规换行。

可解析的图录按错误作品数统计。首版只统计公开作品，后两版按上表分组。缺失、重复或有字段错误的目标 ID 每个计一次。多出的非目标 ID 单独报错。文件损坏、列格式错误或原表被改动时直接拒绝。退出码 0、1、2 分别表示通过、交付不合格、评分器异常。

三份 valid 以人工清单逆序并为字段加引号。三份 wrong 均保持 10 行，依次混入草稿、漏更正 P03 署名、整行恢复 P03 和 P08。专项测试还覆盖整版恢复、保留推广版、全局替换、同名合并、重复 ID、错误展厅和同件作品多字段出错的计数。

五维分值为 0、0、0、2、0。通知直接指出恢复对象，只需按 ID 局部更新字段，没有跨作品依赖。保留同一行已生效的署名更正需要选择性恢复。全程交付一个文件。

## 复现

从仓库根目录执行。标准库自检需要 Python 3.11+。真实基线另需 Docker、官方 mini-swe-agent v2.4.6（a83fcae82d2a08f0ee0c688f9d137b3566c097f8，LF 检出）及 LiteLLM 1.110.2。

```bash
python -I -X utf8 bench.py check task-043
python -I -X utf8 tasks/task-043/validation/test_rollback.py
docker build --network=none -t hw3-task043:1.0.0 tasks/task-043/environment
```

正式模型请求产生费用。在宿主机设置 DEEPSEEK_API_KEY 或使用 mini-swe-agent 用户配置中的同名字段。先确认 deepseek-flash 对应组内要求的版本。首次使用 run-001，重测应递增。脚本自动初始化，拒绝覆盖。

```bash
python -I -X utf8 tasks/task-043/validation/run_baseline.py run-002
python -I -X utf8 bench.py check-result task-043
```

每阶段 24 步、480 秒，使用 DefaultAgent 的步间预算检查。单次模型请求超时 90 秒，命令超时 30 秒。原生 Docker 运行指定 --network=none，task.toml 的 public 仅为保留 Harbor 模板兼容性。容器不挂载宿主机目录。三个阶段共用 /work，回放先前用户消息、助手操作及工具回复，去掉终止提交与退出消息。在每步工作区副本上独立验收，不向模型回传评分，末阶段决定总奖励。

trace.jsonl 保存各阶段新消息、工具调用与返回、模型回执和用量，省略凭据与服务商内部推理字段。result.json 记录回放消息数和公开字段按键排序后的 UTF-8 JSON 摘要。snapshot.json 记录 workspace 文件摘要和缺失的交付。verifier.txt 记录评分退出码、标准输出与标准错误。可在各阶段的 workspace 副本用 python -I 运行对应 tests/verify.py 的绝对路径复核。
