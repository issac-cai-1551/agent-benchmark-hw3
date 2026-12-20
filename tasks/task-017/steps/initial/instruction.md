# 给商户交易安排周结算

运营需要根据已入账交易生成结算排期。补全 `settle.py`。运行 `python3 settle.py transactions.json` 时读取指定的 UTF-8 JSON 文件，并将 JSON 数组输出到标准输出。

每条输入有 `id`、`merchant_id` 和 `posted_on`。编号是区分大小写的字符串，交易编号在输入中唯一。日期为有效的 `YYYY-MM-DD` 本地营业日，各文件使用相同的日期口径。

每笔交易安排到**入账当天或之后的第一个周五**。周五当天入账的交易归入当天批次。逐笔输出 `{"id":"TX-1","settlement_on":"2026-12-25"}` 形式的记录，保留输入顺序。空批次输出 `[]`。

工作区中的 `transactions.json` 可用于自测。保持输入文件原样，使用 Python 3.12 标准库。
