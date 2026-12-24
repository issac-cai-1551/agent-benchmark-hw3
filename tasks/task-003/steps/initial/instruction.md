# 排班与工时汇总 · 首次交付

读取根目录 shifts.json。其中 assignments 为排班记录，每项含 employee、date（YYYY-MM-DD）、shift；shift_hours 为 shift 到工时数的映射。

- roster.csv：首行 date,employee,shift；每条记录一行，按 date、employee 升序。
- hours.json：对象，employee 到其全部排班工时之和的字符串映射。

- 保持输入文件内容不变。
- 全部文件为 UTF-8 普通文件，每个不超过 1000000 字节；JSON 禁用重复键，字符串值按题面要求使用。
- 全部满足才通过，无需提交程序。
