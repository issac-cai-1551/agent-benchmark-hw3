# 报表口径
- daily.csv 列为 date,channel,total，按 (date, channel) 汇总金额。
- channel 为空的记录归入 unknown 参与汇总。
- summary.json 的 uncounted 字段记录 channel 为空的原始记录条数；每当新增空 channel 记录时必须同步更新该计数。
- 不要修改输入文件。
