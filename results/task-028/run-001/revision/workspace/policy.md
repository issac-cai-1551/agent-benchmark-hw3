# 权限规则
- permissions.csv 列为 user,module,decision。对每个用户和每个模块，综合其所有角色的 access 得出 decision。
- 冲突优先级：只要该用户在某模块上有任一角色为 deny，则 decision 为 deny（显式拒绝优先于允许）；否则若有 allow 则为 allow；否则为 none。
- audit.json 为数组，按升序记录所有 decision 为 deny 的 [user, module] 二元组；决策变化时须同步更新。
- 一个用户可拥有多个角色。不要修改输入文件。
