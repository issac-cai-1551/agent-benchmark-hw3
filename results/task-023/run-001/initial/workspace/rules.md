# 脱敏规则
- 输出 redacted.csv，列为 person,email,phone。
- email 脱敏：保留首字符与 @ 之后的域名，中间的本地部分用 *** 代替。
- phone 脱敏：保留后 4 位，前面用 *** 代替。
- 条件规则：当 tier 为 premium 且 active 为 yes 时，该用户 email 整段替换为字符串 PREMIUM，不再按普通 email 规则处理。
- 不要修改输入文件。
