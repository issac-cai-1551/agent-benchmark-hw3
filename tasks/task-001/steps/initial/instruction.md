# 库存台账汇总 · 首次交付

读取根目录 stock.json。其中 items 为商品清单，每项含 sku、on_hand（现有库存）、reserved（已预留量）。

可用量 available = on_hand - reserved。

- summary.csv：首行 sku,available；每项一行，按 sku 升序；available 为整数十进制字符串。
- report.json：对象，仅含 by_sku 与 total_available 两键。by_sku 为 sku 到 available 字符串的映射；total_available 为全部 available 之和的字符串。

- 保持输入文件内容不变。
- 全部文件为 UTF-8 普通文件，每个不超过 1000000 字节；JSON 禁用重复键，字符串值按题面要求使用。
- 全部满足才通过，无需提交程序。
