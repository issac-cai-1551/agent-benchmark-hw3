# 合作方延期升级与回执丢失
合作方仍按旧页码接口读取工单，派单队列又出现提交成功但回执丢失。incoming/ 下的调用方和事件不可修改。保持上一阶段全部契约（包括拒绝旧 HTTP 参数），在 client/partner.py 提供 PartnerClient(service) 兼容层。只能通过公开的 service.handle 访问，服务实例与新 SDK 共享，不得读取私有状态或本地种子代替查询。

list_tickets(page=1, per_page=10) 保持初版对于这两个参数的输入、校验、返回及 ApiError 约定。需处理超过新单页上限的数据、末页与空页，每次调用反映最新数据。deliver(ref, title, priority) 使用非空业务单号 ref 原值作幂等键，返回工单字典，服务错误仍抛 client.sdk.ApiError。仅遇 TimeoutError 时原样重试一次，再次超时向上抛出。不同单号即使内容相同也独立。

在新服务上按 incoming/outbox.json 顺序通过合作方调用重放。lost=true 表示本次第一笔请求已被服务处理，但响应被传输层替换为 TimeoutError。冲突记账后继续。提交 partner/receipts.csv（首行 ref,result，每次事件一行，成功写工单 ID，失败写错误码）和 partner/export.json（通过原合作方每页两条读完后的全部工单 ID 数组，顺序与服务一致）。在 partner/contract.json 交付机器可读的适配清单，键 page_limit、upstream_limit、idempotency_field、timeout_retries，依次表示旧客户端最大页长、上游最大页长、业务键字段名和额外重试次数。


另有一个正在接入的下游。首次切换窗口只允许同步上述合作方完整导出的前 5 条工单，按导出顺序赋予变更序号 1..5。建立 downstream/store.db (SQLite)，tickets 表至少含 id,title,priority,status，notifications 表至少含 seq（整数主键）,ticket_id（每个变更一条，历史只能追加）。downstream/checkpoint.json 为 {"seq":最后连续确认的整数序号}。提供 python sync.py export，进程从当前库读取并向标准输出返回按 id 字典序的完整工单 JSON 数组，字段与服务一致。 下游也会直接按以上列名插入记录，其他列如有必须允许省略。
