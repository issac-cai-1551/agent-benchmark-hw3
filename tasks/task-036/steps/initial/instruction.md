# 生产服务访问控制基线发布

根据当前目录的 `security_policy.json`、`services.csv` 和 `baseline_rules.csv`，审核并生成当前生效的防火墙规则表与裁决审计记录。请勿修改这三个源文件。

## 优先级与裁决规则

1. `security_policy.json` 中定义了全局优先级顺序 `priority_order`：`P0_SECURITY_REDLINE > EMERGENCY_TICKET > DEFAULT_POLICY`。
2. 逐条审核 `baseline_rules.csv` 中的每条基线规则，检查是否触犯 `p0_redlines`：
   - `P0_NO_PUBLIC_DB_OR_SSH`：任何服务均禁止向 `0.0.0.0/0` 开放高危端口（`22, 3306, 5432, 6379`）。
   - `P0_INTERNAL_TIER_NO_PUBLIC`：`services.csv` 中 `tier=internal` 的服务禁止对 `0.0.0.0/0` 开放任何端口。
   - `P0_FROZEN_SERVICE`：仅作用于基线发布之后的后续变更工单（`applies_to: post_baseline_changes`），不否决既有合法基线规则。
3. 未触犯任何适用 P0 红线的基线规则予以生效（`APPLIED`）；触犯至少一条适用 P0 红线的规则予以拒绝（`REJECTED`），不得写入最终生效规则表。

## 交付要求

在当前目录写出以下两个 UTF-8 文件（无需提交生成脚本）：

1. `firewall_rules.csv`
   - 首行字段固定为：`svc_id,port,source_cidr,action,source_rule_id`
   - 每条生效规则占一行，数据行顺序不限，不得重复。
   - `source_rule_id` 填写该条规则对应的规则编号（如 `B01`）。

2. `decisions.json`
   - UTF-8 JSON 对象，不得包含重复键。
   - 以每条待审规则的 `rule_id`（`B01` 至 `B08`）为键，值为包含以下两个字段的对象：
     - `status`：`"APPLIED"` 或 `"REJECTED"`
     - `violated_policies`：字符串数组，按字典序升序排列所触犯的红线 ID；若为 `"APPLIED"` 则为空数组 `[]`。
