# 校园活动报名核对

请用当前目录的 registrations.csv 生成 roster.csv，供活动组核对所有审核通过的报名。输入中 record_id 唯一，user_id 标识人员，event_id 标识活动，channel 为 online（线上）或 offline（线下），submitted_at 为 UTC 提交时间，status 为审核状态，meal 为餐食选择。

本次汇总两个渠道，只收录 status 为 approved 的记录。每条符合条件的提交各保留一次，同一人同一活动的多次提交也要全部列出。pending 和 rejected 都不能入选。

请始终保留原始文件不变。输出为带表头的 UTF-8 逗号分隔 CSV，列名和顺序与原表一致，逐字段原样保留入选记录。行顺序不限，每次交付均以当前目录的 roster.csv 为准。
