# 图书借阅到期统计 · 首次交付

读取根目录 loans.json。其中 loans 为借阅记录，每项含 borrower、book、loan_date（YYYY-MM-DD）；period_days 为 book 到借阅期天数的映射。

到期日 due_date = loan_date + period_days[book] 天。

- due.csv：首行 borrower,book,due_date；每条记录一行，按 borrower、book 升序。
- stats.json：对象，borrower 到其借阅记录总条数的字符串映射，无额外键。

- 保持输入文件内容不变。
- 全部文件为 UTF-8 普通文件，每个不超过 1000000 字节；JSON 禁用重复键，字符串值按题面要求使用。
- 全部满足才通过，无需提交程序。
