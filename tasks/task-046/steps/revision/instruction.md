# 本季结算通知

请按下列顺序完成三批入账，在原工作区按原格式更新 ledger.csv 和 balances.json。保留已有流水和两个输入文件。除另有说明外，ref_id 仍为空。

1. 志愿月活动赠分。按下表顺序给名单内每人增加 50 分，kind 为 gift。

| txn_id | account_id |
|---|---|
| G01 | U01 |
| G02 | U02 |
| G03 | U04 |
| G04 | U06 |
| G05 | U08 |

2. 季度奖励。按账户编号升序，为全部账户逐人发放此刻账户余额的 10%，向下取整。计算基数包括刚才已入账的活动赠分。金额为零也登记一行。kind 为 bonus，交易编号为 Q- 后接账户编号，例如 Q-U01。季度奖励一旦入账，金额锁定。

3. 积分兑换。按下表顺序仅登记 confirmed 的兑换，每笔扣减对应积分。kind 为 redeem，沿用下表交易编号，不能合并同一账户的多笔兑换。

| txn_id | account_id | 积分 | 状态 |
|---|---|---:|---|
| R01 | U02 | 50 | confirmed |
| R02 | U01 | 20 | confirmed |
| R03 | U03 | 22 | confirmed |
| R04 | U04 | 18 | pending |
| R05 | U02 | 15 | confirmed |
| R06 | U05 | 5 | confirmed |
| R07 | U06 | 60 | confirmed |
| R08 | U08 | 60 | confirmed |
