# 仓库整单分配

运行 `python3 solution.py batch.json`。使用 Python 3.12 标准库，输入和输出为 UTF-8 JSON，保留输入文件。编号均为区分大小写的 ASCII 字符串。最多 12 个订单、3 个仓库、4 种 SKU。

输入有 warehouses 和 orders 两个数组。每仓为 {id,stock}，stock 是 SKU 到非负整数的映射。每单为 {id,home,items,value,alternates}。home 是已知仓库编号，items 是非空的 SKU 到正整数需求映射，value 是非负整数，alternates 暂忽略。各类编号在其数组内唯一，仓库编号只用英文字母和数字。缺失 SKU 表示库存为零。

按订单输入顺序尝试从 home 整单发货。任意一项不足时整单未分配，不扣库存。输出 {"assignments":[{"id":"订单","warehouse":"仓库"}],"stock":{"仓库":{"SKU":1}}}。assignments 逐单保留输入顺序，未分配的 warehouse 为 null，stock 包含全部输入仓库及原有 SKU，包括零库存。
