# 费用报销汇总 · 首次交付

读取根目录 expenses.json。其中 items 为报销单，每项含 id、employee、amount_cents（整数分）、category、has_receipt（布尔）。

仅 has_receipt 为 true 的单据进入批准范围。

- approved.csv：首行 id,employee,amount_cents；仅批准单据，按 id 升序。
- totals.json：对象，employee 到其批准金额之和的字符串映射；无批准单据的员工不设键。

- 保持输入文件内容不变。
- 全部文件为 UTF-8 普通文件，每个不超过 1000000 字节；JSON 禁用重复键，字符串值按题面要求使用。
- 全部满足才通过，无需提交程序。
