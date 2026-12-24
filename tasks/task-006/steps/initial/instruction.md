# 工资核算 · 首次交付

读取根目录 payroll.json。其中 tax_free_threshold_cents 为免税额（分），employees 每项含 id、name、dept、base_cents（基本工资，分）、overtime_hours、hourly_rate_cents（加班小时费率，分）。

- gross_cents = base_cents + overtime_hours * hourly_rate_cents
- tax_cents = max(0, gross_cents - tax_free_threshold_cents) 的 10%，向下取整到分
- net_cents = gross_cents - tax_cents

- payslips.csv：首行 id,gross_cents,tax_cents,net_cents；每人一行，按 id 升序，金额为整数十进制。
- summary.json：对象，dept 到该部门 net_cents 之和的字符串映射。
- export.json：对象，id 到 net_cents 字符串的映射。

- 保持输入文件内容不变。
- 全部文件为 UTF-8 普通文件，每个不超过 1000000 字节；JSON 禁用重复键，字符串值按题面要求使用。
- 全部满足才通过，无需提交程序。
