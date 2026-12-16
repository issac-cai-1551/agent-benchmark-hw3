# 出题和交叉审核

用 python3 bench.py new 001 从空白模板创建题目。命令拒绝覆盖已有目录。题号范围为 001 至 050。

| 文件 | 编辑要求 |
|---|---|
| instruction.md | 说明目标、输入、约束、交付路径和可接受差异。学生与 Agent 看到同一份题面 |
| task.toml | 保留 hw3/task-001 形式的唯一名。使用三段版本号，每次影响评分的修改递增版本 |
| environment/workspace/ | 放初始资源。空目录用 .gitkeep 占位，加入实际文件后可删除占位 |
| environment/Dockerfile | 默认 Python 3.12，工作目录 /work。其他依赖在构建阶段安装并锁定版本 |
| solution/solve.py | 以当前目录为工作区生成参考产物 |
| tests/verify.py | 独立核验产物。退出 0 通过，1 答案错误，2 评分异常。诊断用 stdout，stderr 视为异常 |
| solution/solve.sh 与 tests/test.sh | Harbor 入口，默认直接调用上述 Python 脚本，通常不用修改 |
| validation/metadata.json | 填写作者、不同的审核人、类别、目标能力、材料来源及许可 |
| validation/valid/ 与 wrong/ | 两套可覆盖到初始工作区的交付物，一套等价正确，一套含典型错误 |

其他语言可由 Python 入口调起。验收脚本须独立于参考解及 validation/，Harbor 只在验收时提供 tests/。不要从 Agent 工作区导入未经隔离的代码到宿主机。容器构建上下文只放公开材料。

本地 check 每次以干净工作区分别验证参考解通过、等价解通过、典型错误被拒、空交付被拒。每个脚本本地检查限时 60 秒。需更长时间、交互服务或不同判定逻辑的任务应先协调扩展检查方式。

审核人先独立读题，再检查资源完整性、合理替代解、隐藏约束、题目重复和评分误判。实际复跑并在 PR 记录发现和修订。协调人更新 reviews/tracker.csv，记录审核提交、版本、问题与复测编号。状态按 open → draft → reviewed → tested → frozen 维护。
