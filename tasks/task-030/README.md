# D5 · 微服务容器化部署三件套同步

出题人 lcdmiku。已完成基线测试，待组员交叉复核。本页及 validation/ 仅供出题与审核使用。

[第一阶段](steps/initial/instruction.md) → [上线变更通知](steps/revision/instruction.md)

初始阶段从只读服务源码 `app/settings.py` 提取运行镜像、工作目录、启动命令及 7 项默认环境变量，生成一致的 `deploy/app.env`、`deploy/Dockerfile` 与 `deploy/container.json`。修订阶段要求切换为预定义非特权用户 `ledger:10001`、将业务口迁至 `8080` 并把健康探针独立到 `8081` 的 `/readyz`，同时剥离 `DB_PASSWORD` 的明文默认值改为外部密钥注入，其余配置保持原状。

各阶段独立校验两份只读源码的 SHA-256 及三份部署产物的结构与交叉一致性。全部通过得 1 分，漏改任一关联产物或残留敏感键值均得 0 分。
