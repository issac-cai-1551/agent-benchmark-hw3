# 库存台账汇总 · 新增安全库存约束

首次交付的全部规则继续有效，summary.csv 与 report.json 的 by_sku、total_available 不变。在此基础上新增安全库存约束：

- 每项含 safety_stock（安全库存）。available < safety_stock 的 sku 为缺口商品。
- 新增 lowstock.csv：首行 sku,needed；仅含缺口商品，按 sku 升序；needed = safety_stock - available（整数十进制字符串）。
- report.json 新增 low_stock 键：缺口商品 sku 的升序数组。除此之外键与值不变。

- 保持输入文件内容不变。
- 全部文件为 UTF-8 普通文件，每个不超过 1000000 字节；JSON 禁用重复键，字符串值按题面要求使用。
- 全部满足才通过，无需提交程序。
