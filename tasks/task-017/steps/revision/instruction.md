# 调整特定商户的节假日结算批次

运营公布了节假日提前结算安排。继续修改原工作区的 `settle.py`，支持 `python3 settle.py transactions.json --calendar calendar.json`。省略该选项时，沿用原来的周五批次。

`calendar.json` 是 UTF-8 JSON 对象，包含两个数组。

- `merchants` 是商户资料，每条包含唯一的 `id` 和 `region`。
- `advances` 是提前安排，每条包含 `regular_on`（原周五批次）、`advance_on`（该周周一至周四的提前日期）、`region` 和 `merchant_ids`（名单）。每个原批次和区域的组合最多有一条安排。

先按原规则确定交易的周五批次。只有当该原批次有适用安排、商户资料中的区域与安排相同、商户在该条安排的名单上，且交易在提前日期当天或之前入账时，才将结算日改成 `advance_on`。商户资料缺失或任一条件不满足时，保留原周五批次。交易即使错过提前批次，也仍可在原周五结算。

保留原输出结构和输入顺序，保持输入文件原样。
