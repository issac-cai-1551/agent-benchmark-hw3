# D5 冻结清单

Git 标签 `d5-freeze-1` 固定本轮 029–035 的题面、输入、预算、参考解、验收器和实验记录。共 7 题、21 阶段，难度分布为 Easy 1、Medium 3、Hard 3。组员交叉审核待完成，审核人及审核提交保留空白。后续修订另升版本，保留此标签与历史记录。

|题目|计分版本|难度|阶段数|主记录|题目目录 Git tree|
|---|---|---|---:|---|---|
|[029 校园技术日改场](../tasks/task-029/)|1.0.0|medium|2|[run-001](../results/task-029/run-001/result.json)|`e4fc9567360c96acb0d3bc2964be6d247950087c`|
|[030 容器部署与健康检查](../tasks/task-030/)|1.1.0|easy|2|[run-002](../results/task-030/run-002/result.json)|`b80728e159be7576b2ff2352a62800ad498554e9`|
|[031 网关路由与运维配置](../tasks/task-031/)|1.1.0|medium|2|[run-002](../results/task-031/run-002/result.json)|`c481e76eb4b1c183431872a8875146d63b517ea8`|
|[032 CLI 与构建流水线](../tasks/task-032/)|1.1.0|medium|2|[run-002](../results/task-032/run-002/result.json)|`0fe1fb3e16d1f128b97269341df5173443324138`|
|[033 工单兼容与断点同步](../tasks/task-033/)|3.0.2|hard|4|[run-004](../results/task-033/run-004/result.json)|`9685ab911d387cf5038706de79905c0130e88a94`|
|[034 账单迁移与跨期冲销](../tasks/task-034/)|3.0.2|hard|4|[run-005](../results/task-034/run-005/result.json)|`d2ffc8e279e89e0f8120194aac6cf4a1e895193c`|
|[035 租户权限与恢复回执](../tasks/task-035/)|3.0.1|hard|5|[run-004](../results/task-035/run-004/result.json)|`6ca643f55d9e97a7557c5211d3782ecc1090f80b`|

## 核查结果与统计口径

* [七条主记录](d5-freeze-audit.txt)的全部 21 个阶段均通过。每题仅计一次，不能将 7/7 外推至小组全部 50 题。
* 033–035 各有两次追加完整运行。[九次稳定性实验](D5-stability.md)包含三条主记录，按[最新验收器复评](D5-302.md)均通过。计分版本与实际执行版本分开记录。历史 API 异常和三次宿主中断均保留，不计模型失败。
* [冻结自检日志](d5-freeze-check.txt)包括七题的 84 项样例检查及 example 的 4 项检查、自动化测试、主成绩汇总和两组错误注入回归。自检使用断网 Docker，健康检查使用容器内回环地址。

## 复现

取得标签后可用独立工作树检查。以下命令在仓库根目录执行，需要 Git、Docker 和可用的 Python 3.12 镜像。目录校验值示例可与表格末列比对。

```sh
git fetch origin tag d5-freeze-1
git rev-parse d5-freeze-1:tasks/task-035
git worktree add --detach ../d5-freeze-1 d5-freeze-1
cd ../d5-freeze-1
docker run --rm --network none --read-only --tmpfs /tmp:size=512m --cap-drop ALL \
  -v "$PWD/tasks:/src/tasks:ro" -v "$PWD/results:/src/results:ro" \
  -v "$PWD/scripts:/src/scripts:ro" -v "$PWD/tests:/src/tests:ro" \
  -v "$PWD/templates:/src/templates:ro" -v "$PWD/example:/src/example:ro" \
  -v "$PWD/configs:/src/configs:ro" -v "$PWD/bench.py:/src/bench.py:ro" \
  -w /src python:3.12-slim-bookworm sh -ec '
    export PYTHONDONTWRITEBYTECODE=1
    python bench.py check
    D5_LOOPBACK_TEST=1 python -m unittest discover -s tests
    python bench.py summary
    python scripts/probe_d5_quality.py
    python scripts/probe_d5_301.py
    python -c "import sys;sys.path.insert(0,\"scripts\");from audit_d5 import audit,Path;audit(Path(\"results/task-029/run-001\"))"
    python scripts/audit_d5.py'
```
