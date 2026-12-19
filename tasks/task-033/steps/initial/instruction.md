# 工单微服务全栈 API 契约 · 1.0.0 初版交付

当前工作区包含工单服务全栈同仓骨架。请在不修改只读种子数据 `data/seed_tickets.json` 的前提下，对齐并完成 `1.0.0` 初版服务端实现、Python 客户端 SDK、OpenAPI 3.1 规范及错误码手册。

### 1. 服务端接口（`server/api.py`）

保留 `TicketService(seed_path="data/seed_tickets.json")` 类与 `handle(self, method: str, path: str, query: dict | None = None, headers: dict | None = None, body: dict | None = None) -> tuple[int, dict]` 方法。初始化时将种子工单读入实例内存（**严禁将运行期新增工单回写修改 `data/seed_tickets.json`**）。所有错误响应统一返回 `(status_code, {"error": {"code": "<ERROR_CODE>", "retryable": False}})`；未匹配的请求方法或路径统一返回 `404` `NOT_FOUND`。

需支持以下三个端点：

* **`POST /v1/tickets`**（创建工单）：
  * 请求体 `body` 须为含 `"title"`（去除首尾空白后非空的字符串）与 `"priority"`（取值 `"low"`、`"normal"` 或 `"high"`）的对象；不满足时返回 `400` `INVALID_ARGUMENT`。
  * 校验通过后按当前最大编号递增分配 ID（如种子最大为 `T-1005`，首条新增为 `T-1006`），存入内存（`title` 保存去除首尾空白后的字符串，`status` 固定为 `"open"`），返回 `(201, {"ticket": {"id": ..., "title": ..., "priority": ..., "status": "open"}})`。
* **`GET /v1/tickets`**（页码分页查询）：
  * 查询字典 `query` 仅允许可选的 `"page"`（默认 `1`，整数 `>= 1`）与 `"per_page"`（默认 `10`，整数 `1..50`），支持传入整数或纯十进制整数字符串（布尔值视为非法）；若存在未知查询键、非整数或越界参数，返回 `400` `INVALID_PAGE`。
  * 工单按 `id` 字典序升序排列，切片返回 `(200, {"items": [...], "page": page, "per_page": per_page, "total": 总工单数})`。
* **`GET /v1/tickets/stats`**（统计汇总）：
  * `query` 为空或 `None`（若传入非空未知查询键返回 `400` `INVALID_ARGUMENT` 或忽略不传参调用，标准调用不传查询参数），返回 `(200, {"total": 总数, "by_status": {"open": 数量, "closed": 数量}, "by_priority": {"low": 数量, "normal": 数量, "high": 数量}})`。

### 2. 客户端 SDK（`client/sdk.py`）

保留 `ApiError(status_code: int, error_code: str, retryable: bool)` 异常类（含同名实例属性）与 `TicketClient(service)` 类，当服务端返回状态码 `>= 400` 时解析错误信封并抛出 `ApiError`。实现以下三个方法：
* `create_ticket(self, title: str, priority: str = "normal") -> dict`：调用 `POST /v1/tickets`，成功时返回响应中的 `"ticket"` 字典；
* `list_tickets(self, page: int = 1, per_page: int = 10) -> dict`：调用 `GET /v1/tickets`，成功时返回完整 `200` 响应字典；
* `get_stats(self) -> dict`：调用 `GET /v1/tickets/stats`，成功时返回完整 `200` 统计字典。

### 3. OpenAPI 3.1 规范（`spec/openapi.json`）

合法的 UTF-8 JSON 对象（各级键不得重复，支持内联 Schema 或本地 `#/components/...` `$ref` 引用）：
* `"openapi"` 为 `"3.1.0"`，`"info"` 含非空 `"title"` 及 `"version": "1.0.0"`；
* `"paths"` 包含且仅包含 `"/v1/tickets"`（定义 `"post"` 与 `"get"`）和 `"/v1/tickets/stats"`（定义 `"get"`）：
  * `POST /v1/tickets`：无必填 `header` 参数；`requestBody` 标记 `required: true`，其 `application/json` Schema 包含属性 `{"title", "priority"}` 且两者均在 `required` 列表中；`responses` 键集合为 `{"201", "400"}`，其中 `"201"` 的 `application/json` Schema 属性包含 `"ticket"`。
  * `GET /v1/tickets`：查询参数（`in: "query"`）名称集合为 `{"page", "per_page"}`；`responses` 键集合为 `{"200", "400"}`，其中 `"200"` 的 `application/json` Schema 属性集合为 `{"items", "page", "per_page", "total"}`。
  * `GET /v1/tickets/stats`：无必填参数；`responses` 键集合为 `{"200"}`，其 `application/json` Schema 属性集合为 `{"total", "by_status", "by_priority"}`。

### 4. 错误码手册（`docs/error_codes.csv`）

首行固定为 `error_code,http_status,retryable,endpoint`，数据行顺序不限且不得重复，`retryable` 用小写 `true`/`false`。初版精确登记以下三条规则：
* `INVALID_ARGUMENT,400,false,POST /v1/tickets`
* `INVALID_PAGE,400,false,GET /v1/tickets`
* `NOT_FOUND,404,false,*`
