# Task-048 · 播客剪辑工程恢复

D7 选择性撤销，Medium 7/10。任务使用合成的剪辑清单和章节索引，考察跨版本的位置恢复与文件一致性。Agent 初始只获得 environment/workspace 下的 clips.csv 和 markers.csv，后续通知逐阶段发布。以下为出题和复核资料。

## 内容位置与秒数

| 阶段 | 播放顺序 | 总秒数 | 章节数 | 核对重点 |
|---|---|---:|---:|---|
| initial | A B C D | 180 | 8 | A 与 C 共用源素材，按实例区分 |
| revision | A C E D | 160 | 10 | 临时移出 B 和两个章节，插入 10 秒口播 E，并加入四个送审版打点 |
| rollback | A B C E D | 190 | 12 | 恢复 B 及其章节，保留 E 与所有新增标记 |

| 章节 | 送审版秒数 | 实例与片内偏移 | 终版秒数 |
|---|---:|---|---:|
| N01 | 48 | A + 48 | 48 |
| N02 | 80 | C + 20 | 110 |
| N03 | 110 | E + 0 | 140 |
| N04 | 120 | D + 0 | 150 |

参考解在送审版定位新增标记，终版从送审版交付读回新增标记的位置并与原章节合并。每步评分器只读取当前交付及自己 tests/ 下的规则，独立用可信的送审版区间定位新章，防止上一步错误污染标准答案。时间线须满足实例身份、素材、一致的时长和首尾连续。章节还需满足标题与顺序、整数类型、所属实例、片内偏移、绝对时间以及左闭右开边界。

validation/rollback/wrong 将 N02 保持在第 80 秒并改为 B 内第 20 秒。此位置在终版内合法，但指向了另一处内容。额外测试覆盖整版回退、相同绝对秒数落在错误片段、重复使用同一素材、漏恢复原章节、输入篡改和 JSON 错误。

## 复现

从仓库根目录执行。标准库自检需要 Python 3.11+。真实基线另需 Docker、官方 mini-swe-agent v2.4.6（a83fcae82d2a08f0ee0c688f9d137b3566c097f8，LF 检出）及 LiteLLM 1.110.2。

```bash
python -I -X utf8 bench.py check task-048
python -I -X utf8 tasks/task-048/validation/test_rollback.py
docker build --network=none -t hw3-task048:1.0.0 tasks/task-048/environment
```

正式模型请求产生费用。在宿主机设置 DEEPSEEK_API_KEY 或使用 mini-swe-agent 用户配置中的同名字段。先确认 deepseek-flash 对应组内要求的版本。首次使用 run-001，重测应递增。脚本自动初始化，拒绝覆盖。

```bash
python -I -X utf8 tasks/task-048/validation/run_baseline.py run-002
python -I -X utf8 bench.py check-result task-048
```

每阶段 24 步、480 秒，使用 DefaultAgent 的步间预算检查。单次模型请求超时 90 秒，命令超时 30 秒。原生 Docker 运行指定 --network=none，task.toml 的 public 仅为保留 Harbor 模板兼容性。容器不挂载宿主机目录。三个阶段共用 /work，回放先前用户消息、助手操作及工具回复，去掉终止提交与退出消息。在每步工作区副本上独立验收，不向模型回传评分，末阶段决定总奖励。

trace.jsonl 保存各阶段新消息、工具调用与返回、模型回执和用量，省略凭据与服务商内部推理字段。result.json 记录回放消息数和公开字段按键排序后的 UTF-8 JSON 摘要。snapshot.json 记录 workspace 文件摘要和缺失的交付。verifier.txt 记录评分退出码、标准输出与标准错误。可在各阶段的 workspace 副本用 python -I 运行对应 tests/verify.py 的绝对路径复核。
