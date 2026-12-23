# 新增错误码

变更：spec.json 新增错误码 4002，message 为 invalid parameter（4xx）。请按 conventions.md 更新 errors.csv 及相关产物。已有内容不得删除。

说明：依据 conventions.md 的一致性约定，本阶段允许且需要同步修改 client.py 中的 ERROR_MAP，为新增的 4xx 码补充异常类名映射；新增 4xx 码的异常类名约定为 InvalidParameter。已有映射不得删除或更改。除 client.py 外，其余输入文件（spec.json、conventions.md）不得修改。
