# 订单履约与库存 · 新增部分退款约束

首次交付的格式继续有效。输入含 returns 清单（order_id、returned_qty），从现在起生效：

- 有退货记录且 returned_qty > 0 的订单 status 改为 PARTIAL_REFUNDED；其余状态不变。
- 新增 refund.csv：首行 order_id,customer,refund_cents；仅含退货订单，按 order_id 升序；refund_cents = returned_qty * unit_price_cents。
- inventory.json 中退回的单位重新计入库存：剩余 = 初始库存 - 已发货 qty + 已退回 qty。
- 新增 notices.json：对象，仅含发生退款的 customer，值为其退款 order_id 的升序数组。

- 保持输入文件内容不变。
- 全部文件为 UTF-8 普通文件，每个不超过 1000000 字节；JSON 禁用重复键，字符串值按题面要求使用。
- 全部满足才通过，无需提交程序。
