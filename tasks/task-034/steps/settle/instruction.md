# 财务渠道补单与冲销

月结表已经签发。保留之前的全部能力，db/billing.db、两个迁移、reports/tenant_summary.csv、close/ledger.csv 和 close/balances.json 均逐字节冻结。incoming/ 来件只读。当前 close/book.db 中历史 entries 行不得改写，继续按 pos 追加。settlement.py balances 从现在起返回最新余额。

新增 python settlement.py apply 文件路径，成功退出 0。请实际导入 incoming/channel.json 再交付。后续每次均从新进程调用。每批是 JSON 数组，行格式为 [事件号,批内序号,订单号,数量,冲销目标]。批内按序号升序，批次之间按导入先后，不重排已结账历史。事件号全局唯一，包括月结事件，重投同一事件的业务字段一致。已见事件（含被拒记录）直接跳过，不占 pos。订单号和数量为整数。

* 目标为 null 时为普通退款，数量为正，按 close 的订单级剩余额度、累计取整和拒绝规则处理。
* 目标为事件号时是整笔冲销，输入数量固定 0。仅同单已成功且未被冲销过的普通退款可冲销，记 reversed，将该笔的成功数量从订单累计量扣除。其余统一记 invalid，含跨订单、目标尚不存在或目标本身是冲销。拒绝不改变额度，也不在后续追补。
* entries.units 写入原始申请数量（冲销填 0）。每次成功的 cents 等于该订单新累计退款分减旧累计退款分，累计退款分始终为原单 total_cents 乘当前有效退款量除以原单数量向下取整。冲销可能有尾差。拒绝金额为 0。
* 同步交付 live/ledger.csv（表头 pos,event,order_id,units,status,cents，按 pos 排列，含全部历史）和 live/balances.json（包含全部租户，用原始汇总扣除全部已入账净退款分）。允许增加辅助表或列。后续批次须保持账本、查询与报表一致。
