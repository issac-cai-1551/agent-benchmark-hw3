# 跨期退款关账
上一期已归档，保留 revision 全部交付及功能，两个迁移、数据库、汇总 CSV 均须逐字节不变。渠道补发了上期订单退款请求（含未结清订单冲减），只在本期单独记账。incoming/refunds.json 不可修改。

新增 billing/close.py 的纯函数 reconcile(orders, events)，orders 是以整数订单号为键、值为含 tenant_id、units、total_cents 的字典，events 是 [事件号字符串, 渠道序号, 订单号, 正整数退货数量] 列表。序号唯一且可能乱序，重复投递的同一事件完全相同。去重后按序号升序处理。订单不存在记 missing，超过剩余数量记 excess，均不消耗额度。成功记 ok。按原始含税实收或应收金额分摊，不重算优惠或税，累计退款分等于原总分乘累计成功退货量除以原数量向下取整，本次只记增量。

返回按处理顺序的列表，每行 [事件号,订单号,状态,本次退款分]，拒绝时金额为 0。用归档库和渠道文件生成 close/ledger.csv（表头 event,order_id,status,cents）及 close/balances.json（所有租户 ID 到冲减后 grand_total_cents 整数的映射）。


本期关账还需供财务程序查询。在 close/book.db 建立 SQLite 表 entries，至少包含 pos（从 1 连续递增的整数）、event（唯一事件号）、order_id、units（申请量）、status、cents，保留所有去重后的流水，按 pos 升序与 ledger.csv 对齐。交付 python settlement.py balances 命令，在工作区根目录运行，标准输出为与 balances.json 等价的 JSON 对象。
