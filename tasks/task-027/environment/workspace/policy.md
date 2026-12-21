# 日志本地化规则
- local.csv 列为 id,local_time,day_shift。local_time 为 UTC 时间加 8 小时，格式 YYYY-MM-DD HH:MM。day_shift 在转换后日期与 UTC 日期不同时为 yes，否则为 no。
- report.json 的 totals 按转换后的本地日期汇总 value。
- 跨天约束：day_shift 为 yes 的事件，除计入本地次日 totals 外，还必须把其 id 加入 report.json 的 cross_day 列表（升序）；不存在跨天时 cross_day 为空列表。
- 不要修改输入文件。
