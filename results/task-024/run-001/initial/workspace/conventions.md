# 错误码约定
- errors.csv 列为 code,message,severity，每行对应 spec.json 中的一个错误码。
- severity：4xx 记为 client，5xx 记为 server。
- 一致性约定：client.py 中的 ERROR_MAP 必须覆盖 spec.json 中每一个 4xx 错误码，键为错误码，值为对应的异常类名；新增 4xx 码时必须同步补充映射，否则客户端无法识别。
- 已有映射不得删除。
