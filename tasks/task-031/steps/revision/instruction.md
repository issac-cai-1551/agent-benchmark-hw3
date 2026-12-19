# 支付服务内网隔离与调用链路调整

支付安全合规评审要求对现有拓扑做如下调整：

* `payment` 服务不再通过公网网关直接对外暴露，可见性改为 `internal`，监听端口迁移至 `9094`，且因引入支付通道签名校验，其自身 `local_timeout_sec` 调整为 `15` 秒（`payment` 对 `auth` 的调用依赖不变）。
* 外部支付请求统一改由 `order` 服务承接转发，即在 `order` 服务的直接调用依赖中新增 `payment`（`order` 自身的监听端口与 `local_timeout_sec` 不变）。
* 其余服务（`auth`、`catalog`、`worker`）的自身端口、可见性、本地超时与原有调用关系保持不变。

**不要修改 `arch/topology.toml`**（该文件仅作为初始架构基线存档保留）。请在原工作区同步更新 `gateway/routes.json`、`systemd/services.ini`、`monitoring/probes.csv` 与 `firewall/rules.csv`，沿用原格式与计算规范。
