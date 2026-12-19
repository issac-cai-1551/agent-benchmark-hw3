# 电商平台多服务网关与运维配置 · 初版交付

根据当前目录 `arch/topology.toml` 中的基线架构拓扑，生成网关路由、进程守护、健康拨测与内网防火墙四份运维配置文件。**不要修改 `arch/topology.toml`**。

### 超时计算规则

各服务存在有向无环调用依赖 `calls`。任意服务 `S` 的**有效超时**递归定义为：
* 若 `S.calls` 为空，`effective_timeout(S) = S.local_timeout_sec`；
* 若 `S.calls` 非空，`effective_timeout(S) = S.local_timeout_sec + max(effective_timeout(D) for D in S.calls)`。

公网网关路由到公开服务 `S` 的超时为 `effective_timeout(S) + gateway.overhead_sec`。

### 交付文件规范

在当前工作区写出以下四个 UTF-8 文件：

1. `gateway/routes.json` — 公网网关路由配置（JSON 各级键不得重复）。顶层对象仅含 `"routes"` 一个键，值为列表（元素顺序不限，不得重复），**仅收录 `visibility = "public"` 的服务**。每条元素为含以下 4 个字段的对象：
   * `"service"`: 服务名字符串；
   * `"prefix"`: 路由前缀字符串（取 `route_prefix`）；
   * `"upstream"`: 字符串，格式为 `"http://<host>:<port>"`；
   * `"timeout_sec"`: 整数，按上述网关路由超时公式计算。
2. `systemd/services.ini` — 进程守护配置（标准 INI 格式，大小写敏感，禁止重复段或重复键，值不加引号）。为全部 5 个服务各写一个 `[service.<name>]` 段（段顺序不限），每段包含且仅包含以下 4 个键：
   * `bind`: `kind = "http"` 的服务填 `<host>:<port>`，`kind = "worker"` 的服务填 `none`；
   * `visibility`: 服务当前生效的可见性（`public`、`internal` 或 `none`）；
   * `timeout_sec`: 该服务的 `effective_timeout` 十进制整数；
   * `after`: 该服务直接调用依赖 `calls` 按服务名字典序以英文逗号拼接（不含空格，如 `auth,catalog`），无直接依赖填 `none`。
3. `monitoring/probes.csv` — HTTP 健康拨测清单。首行固定为 `service,mode,target_url,expected_status`，数据行顺序不限且不得重复。**仅收录 `kind = "http"` 的服务**（后台 `worker` 无 HTTP 端口，不得收录）：
   * `visibility = "public"` 的服务：`mode` 为 `gateway`，`target_url` 为 `<public_base_url><route_prefix>/health`；
   * `visibility = "internal"` 的服务：`mode` 为 `direct`，`target_url` 为 `http://<host>:<port>/health`；
   * `expected_status` 统一填 `200`。
4. `firewall/rules.csv` — 最小网络放行表。首行固定为 `src_host,dst_host,dst_port,proto`，数据行顺序不限且不得重复，`proto` 固定为 `tcp`。仅放行以下两类必要流量：
   * 公网网关主机（`gateway.host`）访问所有 `visibility = "public"` 服务的监听端口；
   * 每个服务主机访问其直接调用依赖（`calls`）目标服务的监听端口。
