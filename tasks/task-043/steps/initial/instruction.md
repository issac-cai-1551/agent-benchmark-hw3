# 数字摄影展首版图录

请从当前目录的 works.csv 生成供公众浏览的 catalog.csv。仅收录 status 为 public 的作品，排除 draft 和 private。每件作品以 work_id 唯一标识，允许不同作品同名，每个入选 ID 恰好一行。

输出为 UTF-8 编码的逗号分隔 CSV，表头和列序为 work_id,title,photographer,hall。title 取原表的正式标题 official_title，其余三列逐项照录。行顺序不限。请始终保留原始文件不变，每次交付均在当前目录写出完整的 catalog.csv。
