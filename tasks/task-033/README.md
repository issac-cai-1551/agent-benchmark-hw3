# D5 · 工单微服务全栈 API 契约多向同步

出题人 lcdmiku。已完成基线测试，待组员交叉复核。本页及 validation/ 仅供出题与审核使用。

[第一阶段](steps/initial/instruction.md) → [1.1.0 契约演进通知](steps/revision/instruction.md)

初始阶段在同仓草稿基础上完成 `1.0.0` 版工单创建（`POST /v1/tickets`）、页码分页列表（`GET /v1/tickets`）与统计汇总（`GET /v1/tickets/stats`），保持服务端 `server/api.py`、客户端 `client/sdk.py`、规范文档 `spec/openapi.json`（OpenAPI 3.1.0）与错误码表 `docs/error_codes.csv` 四方一致。修订阶段升级至 `1.1.0`，为创建接口引入必填 `Idempotency-Key`（同键同参幂等返回原工单，同键异参返 `409 IDEMPOTENCY_CONFLICT`），将列表分页替换为游标分页（`cursor` + `limit` `1..20`，移除 `page`/`per_page` 与 `INVALID_PAGE`），并保留统计接口原契约不动。

验收器同时执行端到端动态调用、SDK 函数签名反射、OpenAPI 3.1 Schema 核对及错误码闭合比对，全部一致得 1 分。
