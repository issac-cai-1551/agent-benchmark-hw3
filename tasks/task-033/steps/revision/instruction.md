# 1.1.0 接口治理与分页契约升级通知

工单服务即将发布 `1.1.0` 版本，接口契约有以下三项变更：

1. **创建工单强制幂等键（`POST /v1/tickets`）**：
   * 先校验请求头 `Idempotency-Key`（请求头名大小写不敏感）：必须提供去除首尾空白后非空的字符串（以去除首尾空白后的值作为幂等键）；缺失、非字符串或空白时返回 `400` `MISSING_IDEMPOTENCY_KEY`（`retryable: false`）。
   * 再校验请求体 `title` 与 `priority`：不合法时仍返回 `400` `INVALID_ARGUMENT`，且**不得将该幂等键写入幂等缓存**。
   * 同一服务实例内，使用已成功创建过工单的 `Idempotency-Key` 再次请求时：若规范化载荷 `(title.strip(), priority)` 完全一致，不新增工单，直接返回 `(201, {"ticket": 原工单对象})`；若载荷不同，返回 `409` `IDEMPOTENCY_CONFLICT`（`retryable: false`）。
   * SDK 方法签名同步更新为 `create_ticket(self, title: str, priority: str = "normal", idempotency_key: str | None = None) -> dict`（当 `idempotency_key` 非 `None` 时透传 `Idempotency-Key` 请求头）。
2. **列表查询切换为游标分页并收紧单页上限（`GET /v1/tickets`）**：
   * 废弃并移除原 `page` / `per_page` 参数及 `INVALID_PAGE` 错误码。
   * 查询参数切换为可选 `cursor`（上一页最后一条工单的 `id` 字符串；省略、`None` 或空串 `""` 表示从首条开始）与可选 `limit`（默认 `10`，合法范围收紧为整数 `1..20`，支持传入整数或纯十进制整数字符串，布尔值视为非法）：
     * 若 `query` 中包含未知或已废弃的参数名（如 `page`、`per_page`），或 `cursor` 非空但不是当前已存在工单的 `id`，返回 `400` `INVALID_CURSOR`（`retryable: false`）；
     * 若 `limit` 不是合法整数或纯十进制整数字符串（布尔值视为非法）或不在 `1..20` 范围内，返回 `422` `LIMIT_EXCEEDED`（`retryable: false`）（当 `query` 同时存在非法参数名/游标与非法 `limit` 时，先校验未知键与 `limit` 或先校验未知键均可，正常请求与单类错误需精确返回对应状态码）。
   * `200` 响应结构更新为 `{"items": [...], "next_cursor": <str | None>, "has_more": <bool>}`：若本页之后仍有剩余工单，`"has_more"` 为 `true` 且 `"next_cursor"` 为本页最后一条工单的 `"id"`；否则 `"has_more"` 为 `false` 且 `"next_cursor"` 为 `None`（JSON `null`）。
   * SDK 方法签名同步更新为 `list_tickets(self, cursor: str | None = None, limit: int = 10) -> dict`（移除 `page` 与 `per_page` 参数）。
   * OpenAPI 中 `GET /v1/tickets` 的 `limit` 参数 Schema 须显式声明整数边界 `"minimum": 1` 与 `"maximum": 20`，`responses` 键集合更新为 `{"200", "400", "422"}`；`POST /v1/tickets` 须声明 `required: true` 的 `header` 参数 `Idempotency-Key` 并将 `responses` 键集合更新为 `{"201", "400", "409"}`。
3. **统计接口局部豁免（`GET /v1/tickets/stats`）**：
   * 保持原契约不变（无需 `Idempotency-Key`，响应字段与 SDK `get_stats(self)` 不变）。

契约版本（`info.version`）升至 `"1.1.0"`，并在 `docs/error_codes.csv` 中移除已废弃错误码、完整登记当前全部生效错误码（`endpoint` 列按 `METHOD /path` 填写，全局 `NOT_FOUND` 填 `*`）。**不要修改 `data/seed_tickets.json`**，请在原工作区同步更新全部四份交付物。
