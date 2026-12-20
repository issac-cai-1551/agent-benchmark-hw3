# 对预批额度内的住宿报销免复审

财务开始接受已批准的差旅住宿预批。请在原工作区继续修改 `review.py`，支持 `python3 review.py claims.json --approvals approvals.json`。原命令仍要可用。省略 `--approvals` 时按原审批规则处理。

预批文件是 UTF-8 JSON 数组，每项包含 `id`（预批单号，文件内唯一）、`employee_id`、`trip_id`、`status`（`approved` 或 `pending`）和 `limit_cents`（住宿预批额度，单位为分）。报销记录可以额外包含 `approval_id`（引用的预批单号）和 `used_cents`（申请本笔报销前已用的住宿额度，单位为分）。金额和额度均为非负整数。

对于按原规则需要主管审批的报销，只有同时符合以下条件才免复审。

- 费用类别为 `lodging`。
- `approval_id` 指向一份状态为 `approved` 的预批单，员工编号和差旅编号都与报销记录一致。
- 报销记录提供了 `used_cents`，且 `used_cents + amount_cents <= limit_cents`。恰好用完额度也可以免复审。

每条报销记录独立判断，使用该记录给出的已用额度。沿用原审批阈值、输出格式和顺序，保持输入文件原样。
