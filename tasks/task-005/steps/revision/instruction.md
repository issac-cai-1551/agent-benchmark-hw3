# 会员名册与状态统计 · 新增学生认证约束

首次交付的到期规则继续有效，并新增学生认证约束（成员含 student_verified 布尔字段）：

- 已过期会员仍为 EXPIRED，与认证无关。
- 未过期的 student 会员若 student_verified 不为 true，状态改为 UNVERIFIED；其余未过期会员为 ACTIVE。
- registry.csv 仅上述状态变化，格式与排序不变。
- 新增 unverified.csv：首行 id；仅含 UNVERIFIED 会员 id，按升序。无则仅有表头。
- counts.json 改为仅含 ACTIVE、EXPIRED、UNVERIFIED 三键，各状态人数不变地按新状态计数（人数为零也设键，值 "0"）。

- 保持输入文件内容不变。
- 全部文件为 UTF-8 普通文件，每个不超过 1000000 字节；JSON 禁用重复键，字符串值按题面要求使用。
- 全部满足才通过，无需提交程序。
