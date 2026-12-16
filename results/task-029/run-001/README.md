# task-029 · 首次正式基线

采用组内暂定配置。仅冻结本次运行参数，未锁定全组设置。mini-swe-agent v2.4.6 的 DefaultAgent 与 DockerEnvironment 通过百炼调用 deepseek-v4.1-flash-1214。请求传入 enable_thinking=true 和 reasoning_effort=high，返回模型名与推理用量，未回显强度。

两阶段共用断网 Docker 工作区。第二阶段回放第一阶段用户输入和已完成的工具交互，去掉结束提交动作和退出事件。评分在容器外的快照上完成，不反馈给模型。trace.jsonl 按阶段只存新增交互，保留工具调用、返回、用量和结束事件，不含内部推理文本。每阶段 workspace 为交付时的工作区，snapshot.json 为 SHA-256 清单。

| 阶段 | 调用 | 输入 Token | 输出 Token（含推理） | Agent 用时 | 结果 |
|---|---:|---:|---:|---:|---|
| initial | 5 | 22005 | 5725 | 32.293 s | PASS |
| revision | 6 | 83649 | 7306 | 37.332 s | PASS |

模型正确将 C 调往 W2，保留上午 A 的 N1 安排，更新六张证、导引和餐单。第二阶段还检查并转换了 CSV 换行符。两种换行符都满足题面。单次成功仅验证流程与该次表现。

## 复跑

在仓库根目录使用 Python 3.12、Docker、mini-swe-agent==2.4.6、litellm==1.110.2。由本地环境提供 BAILIAN_API_KEY 和 BAILIAN_BASE_URL（兼容模式 v1 地址）。新编号默认不纳入主记录。

```bash
docker build -t hw3-task029:v1 tasks/task-029/environment
python3 bench.py init-result task-029 run-002
LITELLM_LOCAL_MODEL_COST_MAP=True python3 scripts/run_task029.py run-002
python3 bench.py check-result task-029
python3 bench.py summary
```

原始轨迹写入本地 runs/。脚本针对本题，不处理服务异常的自动归档，运行中断时须保留记录并人工分类。

编号迁移说明：此记录及任务自检来自原 task-001。按 task_commit 检出时请使用 tasks/task-001。现编号 task-029，保留原题面、评分器、轨迹和快照，未重新调用模型。
