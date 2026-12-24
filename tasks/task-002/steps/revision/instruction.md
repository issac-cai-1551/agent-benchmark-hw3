# 图书借阅到期统计 · 新增每人借阅上限

首次交付的到期日与条数统计规则继续不变；due.csv 改为四列，stats.json 不变。新增每人最多持有 3 条 ACTIVE 借阅的约束：

- 对同一 borrower 的记录按 (loan_date, book) 升序排列，前 3 条为 ACTIVE，其余为 OVER_LIMIT。
- due.csv：首行 borrower,book,due_date,status；status 取 ACTIVE 或 OVER_LIMIT；行序同前。
- 新增 over_limit.json：对象，仅含超上限的 borrower 到其 OVER_LIMIT 条数的字符串映射。

- 保持输入文件内容不变。
- 全部文件为 UTF-8 普通文件，每个不超过 1000000 字节；JSON 禁用重复键，字符串值按题面要求使用。
- 全部满足才通过，无需提交程序。
