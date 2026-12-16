# 校园技术日 · 发布会务包

根据当前目录 program.csv、rooms.csv、roster.csv 制作同一天的会务包。只统计 state=ok 的参会人。am 和 pm 是报名场次，场次 ID 不随场地变动。场次采用 program 中的排期，除非收到后续调度通知。不要修改三个源文件。

在当前目录写出以下四个 UTF-8 文件。CSV 首行为下列字段，字段顺序固定，数据行顺序不限。不得重复或增加记录。

* schedule.csv — session,slot,room,attendees，每场一行，人数按有效报名计。
* passes.csv — person,am_room,pm_room，每位有效参会人一行。
* signs.csv — building,slot,session,room，每场在实际所在楼宇列一条导引。
* meals.json — 午餐在下午场所在楼宇领取。以楼宇名为键，值为含 veg 和 regular 两个非负整数的对象，分别汇总两种餐的份数。none 不订餐。只列送餐总量大于零的楼宇，缺少的餐种填 0。JSON 键不得重复。

所有文件供不同部门独立使用，最终发布时以最新有效排期为准。无需提交生成代码。
