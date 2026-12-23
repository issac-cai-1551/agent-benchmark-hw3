# 配置生效规则
- request_timeout_ms = request_timeout * 1000。
- total_retry_window = retry_count * backoff_sec * 1000。
- 条件规则：当 request_timeout > 45 时，必须启用重试队列，在生效配置中加入 queue 对象：enabled 为 true，max_wait 为 request_timeout_ms 与 total_retry_window 之和；request_timeout 不超过 45 时不得出现 queue。
- 只写 effective.json，不要修改输入文件。
