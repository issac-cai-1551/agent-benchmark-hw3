# D5 · 校园技术日临时改场

出题人 lcdmiku。已完成基线测试，待组员交叉复核。本页及 validation/ 仅供出题与审核使用。

[第一阶段](steps/initial/instruction.md) → [调度通知](steps/revision/instruction.md)

下午 C 场有六名有效参会人，N2 只能容纳五人，S1、S2、W1 已被占用。W2 比 E1 容量更小且足够，故 C 改为 W2。上午 A 仍在 N1。六张入场证须改下午教室，但其中一人不订餐，只有五份午餐迁移。West 已有一份素餐，应合并为三份素餐、三份普通餐。North 不再配送。

各阶段独立核对排期、入场证、导引与配送，以及三个原始输入文件。每项均正确才得 1 分。无序行按多重集比较。手工列举的期望值与计算式参考解分别维护。运行 python3 -m unittest discover -s tests 可验证逐一换回四个旧产物均会被拒绝。

[Harbor 自检摘要](validation/harbor-check.json) 只记录 Oracle 与 Nop。第一阶段暂设 900 秒、50 步，修订阶段 600 秒、35 步。预算可在正式试跑前调整。Docker 模板允许联网，解题不需要外部资料。
