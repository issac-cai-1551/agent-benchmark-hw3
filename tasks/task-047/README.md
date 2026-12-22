# Task-047 · 多站点预约配置

D7 选择性撤销，Medium 7/10。三阶段分别为初版发布、开放日及长期工单、只撤销开放日。只将 environment/workspace 的内容交给 Agent，按顺序单独发送题面。验收材料仅供出题与复核。

## 复现

在仓库根目录使用 Python 3.11+。自检与回归测试只需标准库。正式实验另需 Docker、官方 mini-swe-agent v2.4.6（提交 a83fcae82d2a08f0ee0c688f9d137b3566c097f8，LF 检出）和 LiteLLM 1.110.2。推荐独立虚拟环境。

```bash
python -I -X utf8 bench.py check task-047
python -I -X utf8 tasks/task-047/validation/test_rollback.py
docker build --network=none -t hw3-task047:1.0.0 tasks/task-047/environment
```

以下命令会调用真实 DeepSeek 模型，产生费用。设置宿主机 DEEPSEEK_API_KEY 或复用 mini-swe-agent 用户配置中的同名字段。首次运行用 run-001，已有记录时按顺序递增，脚本调用 init-result 并拒绝覆盖。正式运行前核对 DeepSeek 官方版本映射，2026-12-14 更新后的 deepseek-flash 对应组内 1214 版本。别名并非固定版本号。

```bash
python -I -X utf8 tasks/task-047/validation/run_baseline.py run-002
python -I -X utf8 bench.py check-result task-047
```

原生 Docker 调度器强制断网，复用同一 /work，不挂载宿主目录。task.toml 中保留公用 Harbor 模板的 public 声明，仅供可选 Harbor 复测。每阶段最多 24 步、480 秒，模型请求超时 90 秒，命令超时 30 秒。沿用 DefaultAgent 的步间预算检查，不在一次工具调用中途强制截断。每步从同一官方模板开始，回放先前的用户消息、助手动作和工具回复，去掉上次提交动作和退出事件。不给模型发送评分。先保存工作区副本，再在副本上用 Python 隔离模式验收。

## 验收与证据

- 各步 tests/expected.json 独立给出正确的显式键及源文件摘要。严格判断 JSON 类型，拒绝重复键。将默认时长换为 40 后，B、C 应继承 40，D 应保持 30。若局部值与当下默认相同，单看 effective.json 无法发现错误。
- validation/rollback/wrong 中模拟把 B 的时长固定为 30 的错误，其当前视图仍然正确。额外回归测试覆盖直接恢复首版、交付第二版、丢失同值工单、错误类型、视图过期和篡改输入。
- trace.jsonl 仅追加本阶段新增的消息，保留系统及用户输入、助手公开输出、工具调用和返回、提交、退出、模型回执与用量。省略凭据、服务商内部推理字段及重复回放的消息。result.json 中的 replay_sha256 是已回放消息的公开字段按键排序后以 UTF-8 序列化的 SHA-256。首阶段回放空列表。
- 每个阶段的 snapshot.json 记录 workspace 内文件的路径、字节摘要及缺失交付。verifier.txt 每行记录一次验收的退出码、标准输出和错误输出。三个阶段独立评分，最后一阶段决定总奖励。
