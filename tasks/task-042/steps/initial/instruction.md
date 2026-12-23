# 供应链干线运力基线调度

根据当前目录的 `dispatch_policy.json`、`routes.csv` 和 `orders.csv`，为全部订单生成基线调度方案、线路运力占用统计与异常清单。请勿修改这三个源文件。

## 调度与优先级规则

严格遵循 `dispatch_policy.json` 中的 `priority_order`：

1. **分配顺序（`ORDER_PRIORITY`）**：将所有订单按 `(order_tier_rank[priority_tier], order_id)` 升序排序依次分配（`STRATEGIC` 优先于 `EMERGENCY`，再优先于 `STANDARD`；同等级按 `order_id` 升序）。
2. **可用线路筛选（`COLD_CHAIN_SAFETY` & `ROUTE_CAPACITY_AND_CLOSURE`）**：
   - 必须与订单 `zone` 相同且 `status == "OPEN"`。
   - 若订单 `temp_class == "COLD"`，线路必须满足 `cold_capable == "true"`；`AMBIENT` 订单可使用任意状态开放且同区的线路。
   - 线路剩余运力必须 `>= order.units`。
3. **选路策略**：在全部可用线路中选择 `cost_per_unit` 最低者；若运费相同，选 `route_id` 字典序最小者。总运费 `cost = units * cost_per_unit`。
4. **异常处理（`exceptions.csv`）**：若无可用线路，则该订单标为 `status="UNFULFILLED"`、`route_id="NONE"`、`cost=0`，并按以下优先级确定异常原因：
   - 同区无任何 `OPEN` 线路 → `ROUTE_CLOSED`
   - 订单为 `COLD` 且同区无任何 `OPEN` 且 `cold_capable=true` 的线路 → `NO_COLD_ROUTE`
   - 否则（存在兼容开放线路但剩余运力不足）→ `INSUFFICIENT_CAPACITY`

## 交付要求

在当前目录写出以下三个 UTF-8 文件（无需提交生成脚本）：

1. `dispatch_plan.csv` — 首行字段固定为：`order_id,status,route_id,units,cost`（`status` 为 `ALLOCATED` 或 `UNFULFILLED`；数据行顺序不限）。
2. `route_utilization.json` — UTF-8 JSON 对象（不得含重复键），以全部线路 `R1` 至 `R6` 为键，值为：
   `{"used_units": <int>, "remaining_units": <int>, "orders": [<已分配订单ID升序列表>]}`。
3. `exceptions.csv` — 首行字段固定为：`order_id,reason`（仅收录 `UNFULFILLED` 的订单，无则只留表头）。
