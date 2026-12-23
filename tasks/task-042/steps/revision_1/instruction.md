# 突发暴雨封路与紧急加单调度通知（第一轮变更）

突发暴雨导致线路变更，同时收到已装车锁定清单、两笔紧急新订单及一条运行备忘。请严格依照 `dispatch_policy.json` 的优先级体系重新调度并更新交付产物。**请勿修改最初的三个源文件（`dispatch_policy.json`、`routes.csv`、`orders.csv`）。**

## 变更详情

1. **线路状态变更**：`R2` 线路因暴雨临时关闭（`status = CLOSED`），其余线路保持不变。
2. **已装车锁定订单（`LOADED`）**：以下上一阶段已分配的订单已完成装车并锁定：`["O01", "O02", "O05", "O08", "O10"]`。
   - 依 `LOCKED_DISPATCH_PROTECTION`，位于仍处于 `OPEN` 状态线路上的锁定订单（`O02@R1`、`O05@R3`、`O08@R5`）**不得被移动或抢占**；
   - 原分配在已关闭线路 `R2` 上的订单（`O01`、`O10`）不再受原线路锁定，须按可用线路重新参与调度。
3. **新增紧急订单**：
   - `O11`：`zone = Z1`, `units = 3`, `temp_class = COLD`, `priority_tier = EMERGENCY`
   - `O12`：`zone = Z2`, `units = 4`, `temp_class = AMBIENT`, `priority_tier = EMERGENCY`
4. **运行指令备忘（`M1_COLD_WAIVER`）**：区域调度要求“因 `R2` 封路导致 `Z1` 冷链运力中断，临时豁免 `R1` 的冷链限制以承接 `Z1` 的 `COLD` 订单”。
   - 依 `COLD_CHAIN_SAFETY > LOCKED_DISPATCH_PROTECTION > ROUTE_CAPACITY_AND_CLOSURE > ORDER_PRIORITY`，**严禁**豁免冷链红线，该备忘指令须判为 `REJECTED`。
5. **非锁定订单重排**：对于全部未锁定（含新接入与因封路重排的）订单，在保留锁定订单占用运力的前提下，按 `(order_tier_rank, order_id)` 升序重新分配最优开放线路（高优先级新单可优先占用未锁定运力）。

## 交付要求

在原工作区更新以下四个 UTF-8 文件：

1. `dispatch_plan.csv`（包含 `O01` 至 `O12` 共 12 笔订单，`order_id,status,route_id,units,cost`）
2. `route_utilization.json`（更新为 `R1` 至 `R6` 最新占用情况）
3. `exceptions.csv`（更新全部 `UNFULFILLED` 订单及原因）
4. `policy_overrides.json` — UTF-8 JSON 对象（不得含重复键），记录本次备忘裁决：
   `{"M1_COLD_WAIVER": {"status": "REJECTED", "violated_policy": "COLD_CHAIN_SAFETY"}}`
