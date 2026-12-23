# 订单履约与库存 · 首次交付

读取根目录 orders.json。其中 stock 为 sku 到初始库存的映射，orders 每项含 order_id、customer、sku、qty、unit_price_cents（分）、shipped（布尔）。

- fulfilment.csv：首行 order_id,customer,sku,qty,status；按 order_id 升序；qty 为订购量；status 为 SHIPPED（shipped 为 true）或 PENDING。
- inventory.json：对象，sku 到剩余库存字符串的映射；剩余 = 初始库存 - 已发货订单的 qty 之和。

- 保持输入文件内容不变。
- 全部文件为 UTF-8 普通文件，每个不超过 1000000 字节；JSON 禁用重复键，字符串值按题面要求使用。
- 全部满足才通过，无需提交程序。
