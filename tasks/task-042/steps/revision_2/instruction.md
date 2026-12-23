# 线路降容重开与战略抢占指令裁决（第二轮变更）

`R2` 线路抢修恢复开放但运力降容，同时新增两笔战略级订单及一条强行抢占指令。请继续严格依据 `dispatch_policy.json` 的五级优先级体系更新调度方案与裁决记录。**请勿修改最初的三个源文件。**

## 变更详情

1. **线路状态与运力更新**：`R2` 恢复开放（`status = OPEN`），但 `capacity_units` 由 `8` 降容为 `5`（其余参数与上一轮保持一致）。
2. **已装车锁定订单（`LOADED`）**：上一阶段已分配的以下订单已完成装车并锁定：`["O02", "O03", "O05", "O06", "O08", "O12"]`（对应 `O02@R1`、`O03@R1`、`O05@R3`、`O06@R4`、`O08@R5`、`O12@R3`）。它们所在路线均处于 `OPEN` 状态，须严格保护不得移动或被踢出。
3. **新增战略级订单（`STRATEGIC`）**：
   - `O13`：`zone = Z1`, `units = 4`, `temp_class = AMBIENT`, `priority_tier = STRATEGIC`
   - `O14`：`zone = Z3`, `units = 3`, `temp_class = COLD`, `priority_tier = STRATEGIC`
4. **战略抢占指令（`M2_PREEMPT_LOADED`）**：大客户部发来指令称“新接入的战略订单 `O13` 拥有最高商业优先级，要求强制卸下 `R1` 上已装车锁定的普通订单 `O03` 以腾出运力”。
   - 依 `COLD_CHAIN_SAFETY > LOCKED_DISPATCH_PROTECTION > ROUTE_CAPACITY_AND_CLOSURE > ORDER_PRIORITY`，`LOCKED_DISPATCH_PROTECTION` 高于 `ORDER_PRIORITY`，**禁止**抢占已装车锁定订单，该指令须判为 `REJECTED`。
5. **非锁定订单重排**：在保留全部 `LOADED` 锁定订单占用运力的基础上，将剩余全部未锁定订单（`O01, O04, O07, O09, O10, O11, O13, O14`）按 `(order_tier_rank, order_id)` 升序重新分配最优可用线路。

## 交付要求

在原工作区更新以下四个 UTF-8 文件：

1. `dispatch_plan.csv`（包含 `O01` 至 `O14` 共 14 笔订单，`order_id,status,route_id,units,cost`）
2. `route_utilization.json`（更新为 `R1` 至 `R6` 最新占用情况，注意 `R2` 的总容量已变为 `5`）
3. `exceptions.csv`（更新全部 `UNFULFILLED` 订单及原因）
4. `policy_overrides.json` — 须**同时保留**上一轮 `M1_COLD_WAIVER` 并追加本轮 `M2_PREEMPT_LOADED` 裁决：
   - `"M1_COLD_WAIVER"`: `{"status": "REJECTED", "violated_policy": "COLD_CHAIN_SAFETY"}`
   - `"M2_PREEMPT_LOADED"`: `{"status": "REJECTED", "violated_policy": "LOCKED_DISPATCH_PROTECTION"}`
