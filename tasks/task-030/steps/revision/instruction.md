# 上线安全与端口隔离变更

上线评审要求对现有容器化部署方案进行以下三项调整：

1. **禁止以 root 运行**：容器运行身份统一切换为 `app/settings.py` 预定义的专用非特权账户，标识格式统一采用 `<RUNTIME_USER>:<RUNTIME_UID>`（`Dockerfile` 的 `USER` 指令与编排清单的 `run_as_user` 字段均使用该格式；`Dockerfile` 中是否额外编写创建账户的 `RUN` 指令不限）。
2. **业务端口迁移与健康探针独立**：主业务端口 `APP_PORT` 调整为 `8080`；管理与探针端口独立为 `ADMIN_PORT=8081`，健康探针路径改为 `/readyz`。
3. **敏感凭据外置**：数据库密码 `DB_PASSWORD` 改为由外部密钥管理系统注入，禁止在 `deploy/app.env`、`deploy/Dockerfile`（`ENV` 或 `ARG`）及 `deploy/container.json` 的 `"env"` 中保留该键或其默认值，仅在 `"secret_env"` 中登记。

其余环境变量默认值、基础镜像、工作目录和启动命令保持不变。保留 `app/` 目录下的源码文件不变，在原工作区同步更新 `deploy/` 下的全部交付物并沿用原格式规范。
