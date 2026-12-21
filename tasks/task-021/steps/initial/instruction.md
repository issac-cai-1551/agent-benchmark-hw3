# 排程待发通知

运行 `python3 solution.py batch.json`。保持输入文件原样，使用 Python 3.12 标准库。输入及输出都是 UTF-8 JSON。capacity 给出从槽 0 起每槽的发送容量，最多 8 个槽。jobs 是最多 8 项通知，每项为 {id,user,ready,due,value,urgent}。编号是区分大小写的字符串，id 唯一。ready、due 是有效槽编号且 ready <= due，二者均含边界。value 是非负整数，urgent 是布尔值。

按输入顺序逐条分配到 [ready,due] 内尚有容量的最早槽。每条占一个容量。无可用槽填 null。输出 {"schedule":[{"id":"n1","slot":0}],"remaining":[0,1]}。schedule 保留输入顺序，remaining 是每个槽的剩余容量。
