# 多环境 CI/CD 基线发布配置生成

根据当前目录的 `precedence_policy.json`、`global_defaults.json`、`services.json` 和 `env_constraints.json`，为 `dev`、`staging`、`prod` 三个环境下的全部 4 个服务（共 12 个发布目标）解析基线生效配置，并生成发布清单。请勿修改这四个源文件。

## 配置解析规则

1. 数值字段（`replicas`、`timeout_ms`）按 `ENV_OVERRIDE > SERVICE_DEFAULT > GLOBAL_DEFAULT` 取值，即优先使用 `services.json` 中对应环境 `env_overrides[env]` 的设定，其次使用服务级默认值，最后使用 `global_defaults.json`。
2. `feature_flags` 为全局默认、服务级默认及当前环境覆写中所有开关的并集，按字典序升序去重排列。
3. `frozen` 布尔值根据 `env_constraints.json` 中对应环境的 `frozen_services` 列表判定。

## 交付要求

在当前目录写出以下两个 UTF-8 文件（无需提交生成脚本）：

1. `effective_deployments.json`
   - UTF-8 JSON 对象，不得包含重复键。
   - 外层键为环境名（`"dev"`、`"staging"`、`"prod"`），内层键为服务名（`"checkout"`、`"search"`、`"inventory"`、`"notifier"`），值为：
     `{"replicas": <int>, "timeout_ms": <int>, "feature_flags": [...], "frozen": <bool>}`。

2. `release_manifest.csv`
   - 首行字段固定为：`env,service,replicas,timeout_ms,feature_flags,frozen`
   - 12 个发布目标各占一行，数据行顺序不限。
   - `feature_flags` 使用分号 `;` 连接升序后的开关列表（若为空则填 `NONE`）；`frozen` 写小写 `true` 或 `false`。
