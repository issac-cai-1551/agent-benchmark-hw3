# 工资核算 · 新增社保与累进税约束

gross_cents 的算法继续不变。在此基础上新增社保与累进个税，全部金额为分：

- insurance_cents = gross_cents 的 8%，下限 20000，上限 80000（先按 8% 计算再夹取）。
- 应纳税所得 taxable = gross_cents - insurance_cents。tax 按累进：taxable 不超过 500000 的部分 0%；500000 至 1000000 的部分 10%；超过 1000000 的部分 20%；各档向下取整到分后相加。
- net_cents = gross_cents - insurance_cents - tax_cents。

- payslips.csv 改为首行 id,gross_cents,insurance_cents,tax_cents,net_cents，行序不变。
- summary.json 与 export.json 按新 net_cents 重算并保持交叉一致。

- 保持输入文件内容不变。
- 全部文件为 UTF-8 普通文件，每个不超过 1000000 字节；JSON 禁用重复键，字符串值按题面要求使用。
- 全部满足才通过，无需提交程序。
