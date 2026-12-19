# D5 · 微服务网关路由与运维配置链路传播

出题人 lcdmiku。已完成基线测试，待组员交叉复核。本页及 validation/ 仅供出题与审核使用。

[第一阶段](steps/initial/instruction.md) → [支付隔离变更通知](steps/revision/instruction.md)

初始阶段根据只读架构拓扑 `arch/topology.toml` 生成一致的网关路由 `gateway/routes.json`、进程守护 `systemd/services.ini`、健康拨测 `monitoring/probes.csv` 与最小防火墙放行表 `firewall/rules.csv`。修订阶段将 `payment` 从公网暴露服务收敛为仅限 `order` 内网新端口 `9094` 访问（本地超时放宽至 `15s`），触发网关 `/payments` 下线、调用链超时级联增长（`payment=19s` → `order=25s` → 网关 `/orders=28s`、`worker=55s`）、`order` 启动依赖更新、`payment` 拨测切至内网直连以及防火墙规则替换。

两阶段均校验 `arch/topology.toml` 的 SHA-256 及四份异构运维产物的结构与交叉一致性，全部正确得 1 分。
