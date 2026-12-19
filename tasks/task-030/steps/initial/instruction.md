# 微服务容器化部署 · 初版配置交付

根据当前仓库 `app/settings.py` 与 `app/server.py` 中的服务定义，在 `deploy/` 目录下生成初版容器化部署配置。**不要修改 `app/` 目录下的任何文件**。

请在 `deploy/` 目录写出以下三个 UTF-8 文件：

1. `deploy/app.env` — 环境变量模板。每条配置占一行，格式为 `KEY=VALUE`（允许空行、`#` 开头的整行注释及值两侧配对的单/双引号；键名不得重复，不要添加 `export ` 前缀）。初版需完整包含 `app/settings.py` `DEFAULT_ENV` 中的全部 7 项环境变量及其源码默认值。
2. `deploy/Dockerfile` — 容器镜像构建文件，需满足：
   * `FROM` 采用源码中的 `PYTHON_IMAGE`；
   * `WORKDIR` 设为源码中的 `APP_WORKDIR`，并将仓库 `app` 目录复制到工作目录下；
   * 使用 `EXPOSE` 声明服务当前实际监听的全部去重端口（初版业务口与管理口共用 `8000`）；
   * 初版以默认 `root` 身份运行（不设置 `USER`，或设为 `USER root`）；
   * 使用 `HEALTHCHECK`（不得为 `NONE`）通过 `CMD` 请求当前生效的健康检查端口与路径。统一使用镜像自带探针命令 `python -m app.server --probe http://127.0.0.1:<管理端口><健康路径>`，端口与路径写实际值。可用 python3、localhost、Docker CMD 的 shell 或 JSON 数组形式，不附加其他命令；
   * 使用 `CMD` JSON 数组格式声明源码 `ENTRYPOINT_CMD` 指定的模块启动命令（解释器写 `python` 或 `python3` 均可）；
   * 若在 `Dockerfile` 中额外声明 `ENV`，其键值不得与生效环境变量配置冲突。
3. `deploy/container.json` — 容器编排清单，顶层为含以下 8 个字段的 JSON 对象（各级 JSON 键均不得重复）：
   * `"service"`: 字符串，取源码 `SERVICE_NAME`；
   * `"image_base"`: 字符串，取源码 `PYTHON_IMAGE`；
   * `"workdir"`: 字符串，取源码 `APP_WORKDIR`；
   * `"run_as_user"`: 字符串，初版固定为 `"root"`；
   * `"ports"`: 升序去重整数列表，列出全部对外监听端口（初版为 `[8000]`）；
   * `"healthcheck"`: 含 `"port"`（整数）和 `"path"`（字符串）的对象（初版为 `{"port": 8000, "path": "/healthz"}`）；
   * `"env"`: 非敏感默认环境变量对象（键与值均为字符串，初版含全部 7 项默认环境变量）；
   * `"secret_env"`: 由外部密钥管理系统注入、不在模板保留默认值的变量名升序字符串列表（初版为 `[]`）。
