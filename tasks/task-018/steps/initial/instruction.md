# 记录场馆预约的取消费用

补全 `billing.py`。财务会把事件分批投递，每次在新进程执行 `python3 billing.py apply STATE EVENTS.json`。工作状态保存在指定路径 `STATE`，首次运行时创建。可以自行选择文件格式。输入是按投递顺序排列的 UTF-8 JSON 数组。只考察单进程顺序投递。

取消事件的 `type` 为 `cancel`，还包含 `event_id`、`booking_id`、`venue`、`starts_at`、`ends_at` 和 `cancelled_at`。编号、场馆编码和事件类型区分大小写。日期时间为 UTC，格式为 `YYYY-MM-DDTHH:MM:SSZ`，预约时长为正，取消不晚于预约开始。每笔预约有且只有一条取消事件，可以原样重复投递。不同事件的 `event_id` 唯一。

距预约开始不足 24 小时取消，应收 3000 分。提前至少 24 小时，余额为 0。每个首次生效的取消事件都追加一条流水，即使金额为 0。重复的 `event_id` 不产生变化。状态文件还须保留每笔取消事件的全部原始字段，供财务核查。

`python3 billing.py report STATE` 在标准输出打印 JSON 对象。字段 `entries` 是按追加顺序排列的流水数组，每项为 `{"event_id":"e1","booking_id":"b1","delta_cents":3000}`。字段 `balances` 是预约编号到当前余额的映射，包含余额为 0 的预约。空状态输出空数组和空映射。报告不改变逻辑状态。保持事件输入文件原样，使用 Python 3.12 标准库。
