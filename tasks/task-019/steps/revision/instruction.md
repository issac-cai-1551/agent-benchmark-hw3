# 加入争议保全

保持原命令和输出结构。输入可增加 amendments，缺省视为空。每项含 hold（保全通知编号）、seq（全局唯一发布序号）、from、until、ids（适用文档编号数组）、enabled（本阶段固定 true）。本阶段每个 hold 最多一条，输入可乱序。只有 seq <= known、from <= day < until 且文档列在 ids 中时，该通知才生效。holds 输出所有生效的通知编号，按 ASCII 升序，即使文档尚不到归档年龄也须列出。存在生效保全时不归档。
