# 归档决策回查

运行 `python3 solution.py batch.json`，读取 UTF-8 JSON 对象，输出一个 JSON 值。使用 Python 3.12 标准库，保持输入原样。编号均为非空、区分大小写的 ASCII 字符串。日、序号均为非负整数。

输入包含 documents（每项为 id、created，编号唯一）及 queries（每项为 day、known，分别表示业务日和当时已知的发布序号）。此阶段 known 不影响结果。对每条查询，保留原查询顺序，输出一个按文档 id 升序排列的数组。每个文档输出 {"id":"A","archive":true,"holds":[]}。当 day - created >= 30 时归档，否则留在线上。即使查询日早于 created，也输出该文档，archive 为 false。
