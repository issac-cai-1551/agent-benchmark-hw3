# 微服务 API 网关路由与限流引擎实现

请补全当前目录下的 Python 模块 `gateway_engine.py` 中的 `evaluate_request(req: dict, rules: list[dict], policy: dict) -> dict` 函数，并基于 `gateway_policy.json`、`routes.json` 和 `sample_requests.json` 生成路由决策表与冲突审计报告。**请勿修改这三个 JSON 源文件。**

## 规则匹配与冲突裁决规范

1. **规则匹配条件**：一条规则匹配请求 `req`，当且仅当同时满足：
   - `rule["tenant"] in ("*", req["tenant"])`
   - `rule["region"] in ("*", req["region"])`
   - `rule["method"] in ("*", req["method"])`
   - 路径匹配：`match_type == "exact"` 时要求 `req["path"] == rule["path"]`；`match_type == "prefix"` 时要求 `req["path"].startswith(rule["path"])`。
2. **默认兜底**：若无任何规则匹配，返回：
   `{"action": "DENY", "backend": "none", "effective_rate_limit": 0, "matched_rule": "DEFAULT_DENY", "cap_applied": "NONE", "matching_rules": [], "deciding_factor": "NONE"}`
3. **冲突裁决优先级**：当有 1 条规则匹配时，`deciding_factor` 为 `"SINGLE_MATCH"`。当有 2 条及以上规则匹配时，从全部匹配规则集合 `pool` 出发，严格按 `policy["precedence_order"]` 逐级筛选（每级仅保留当前维度最优的规则）：
   1. `EXPLICIT_DENY`：`action == "DENY"` 优于 `"ALLOW"`。
   2. `TENANT_OVERRIDE`：具体租户（`tenant != "*"`）优于通配符（`tenant == "*"`）。
   3. `PATH_SPECIFICITY`：`match_type == "exact"` 优于 `"prefix"`；同类型时 `len(path)` 越长越优。
   4. `RULE_PRIORITY_NUM`：整数 `priority` 越小越优。
   - **决胜因子（`deciding_factor`）**：记录上述四级中**第一个**使候选集合 `pool` 数量严格缩小的维度名称；若走完四级仍有多条规则并列，取 `rule_id` 字典序最小者，此时 `deciding_factor` 为 `"RULE_ID_TIEBREAK"`。
4. **限流封顶计算（`effective_rate_limit` 与 `cap_applied`）**：
   - 若胜出规则为 `DENY`：`effective_rate_limit = 0`，`cap_applied = "NONE"`。
   - 若胜出规则为 `ALLOW`：
     - `is_exempt = req["tenant"] in policy.get("exempt_tenants", [])`
     - `base_cap = policy["vip_max_rpm"] if is_exempt else policy["global_max_rpm"]`
     - `base_name = "VIP_CAP" if is_exempt else "GLOBAL_CAP"`
     - `reg_cap = policy.get("region_caps", {}).get(req["region"])`（若该区域未配置上限则为 `None`）
     - `effective = min(rule["rate_limit"], base_cap)`（若 `reg_cap` 不为 `None`，则再与 `reg_cap` 取最小值）。
     - 若 `effective == rule["rate_limit"]`，则 `cap_applied = "NONE"`；否则若同时等于 `base_cap` 与 `reg_cap`，则 `cap_applied = "BOTH_CAP"`；否则若等于 `reg_cap`，则 `cap_applied = "REGION_CAP"`；否则为 `base_name`。
5. **返回字段**：`evaluate_request` 返回字典须包含：`action`、`backend`、`effective_rate_limit`（`int`）、`matched_rule`、`cap_applied`、`matching_rules`（全部匹配规则 ID 升序列表）、`deciding_factor`。

## 交付要求

1. 已正确实现的 `gateway_engine.py`（评测器将直接导入并运行隐藏单元测试）。
2. `routing_decisions.csv` — 首行字段固定为：`req_id,action,backend,effective_rate_limit,matched_rule,cap_applied`，15 条请求各占一行，顺序不限。
3. `conflict_report.json` — UTF-8 JSON 对象（不得含重复键），仅收录 `len(matching_rules) >= 2` 的 `req_id`，值为：
   `{"matching_rules": [...], "winner": "<rule_id>", "deciding_factor": "<factor>"}`。
