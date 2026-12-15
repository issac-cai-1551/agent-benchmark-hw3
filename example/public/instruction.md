# 门店月结

读取当前目录 orders.csv，仅汇总 status 为 paid 的行。按门店分别累加 cents 整数金额，写入 report.json。输出为单个 JSON 对象，键为有已支付订单的门店名，值为整数分。键顺序不限，不写入其他字段。
