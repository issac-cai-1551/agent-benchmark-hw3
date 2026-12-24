# 会员名册与状态统计 · 首次交付

读取根目录 members.json。其中 as_of 为统计基准日（YYYY-MM-DD），members 为会员清单，每项含 id、name、plan、expires（到期日）。

状态规则：expires < as_of 为 EXPIRED，其余为 ACTIVE。

- registry.csv：首行 id,name,plan,state；全部会员一行，按 id 升序。
- counts.json：对象，仅含 ACTIVE 与 EXPIRED 两键，值为各状态人数的字符串。

- 保持输入文件内容不变。
- 全部文件为 UTF-8 普通文件，每个不超过 1000000 字节；JSON 禁用重复键，字符串值按题面要求使用。
- 全部满足才通过，无需提交程序。
