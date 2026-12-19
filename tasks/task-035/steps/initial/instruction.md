# 多环境特性开关与 RBAC 权限编译中心 · 初版基线（Stage 1: `initial`）

根据当前目录只读基线策略 `policy/baseline.toml`，编译生成多环境运行时配置、Python 权限求值引擎、RBAC 权限真值表、CI 冒烟测试计划及发布审计日志。**不要修改 `policy/baseline.toml`**。

### 特性生效与权限判定规则

系统固定包含三套环境 `dev`、`staging`、`prod` 与四种角色 `viewer`、`analyst`、`auditor`、`admin`。
* **特性生效条件**：特性 `F` 在环境 `E` 中**生效（`True`）**，当且仅当：
  1. `E` 属于 `F` 当前配置开启的环境列表 `enabled_envs`（且 `F` 未出现在动态模拟禁用集合 `force_disable` 中）；
  2. `F` 的所有前置依赖特性 `requires` 在环境 `E` 中均已**生效**。
* **动作授权条件**：角色 `R` 在环境 `E` 中允许执行动作 `A`（`True`），当且仅当存在某个绑定动作 `A` 的特性 `F` 在环境 `E` 中**生效**，且 `R` 属于 `F` 在环境 `E` 的 `grant_roles[E]` 列表。

### 交付物规范

请在当前工作区完成并保持以下五类（共七份）UTF-8 产物一致：

1. `build/env/dev.json`、`build/env/staging.json`、`build/env/prod.json` — 三套环境的编译后运行时配置（JSON 各级键不得重复）。每个文件包含且仅包含以下 3 个顶层键：
   * `"environment"`: 当前环境名字符串（`"dev"`、`"staging"` 或 `"prod"`）；
   * `"features"`: 当前阶段全部已知特性名到生效布尔值（`true`/`false`）的映射对象；
   * `"active_actions"`: 当前阶段全部已知非空动作名到该环境下获授权角色**按字典序升序排列**的字符串列表映射（该动作在当前环境无人获授权时填 `[]`）。
2. `engine/evaluator.py` — 实现独立的 Python 策略求值引擎 `PolicyEvaluator()`（无必传构造参数，内部必须实时执行依赖图与覆盖规则求值，不能仅读取静态预编译 JSON 文件）：
   * `effective_features(self, env: str, force_disable: set[str] | list[str] | None = None) -> dict[str, bool]`：返回 `env` 环境下当前阶段全部特性的生效布尔字典；传入 `force_disable` 时，将该集合内的已知特性视作在 `env` 中强制关闭并按依赖规则重新求值（`force_disable` 中若出现未知特性名则直接忽略）；若 `env` 不是合法环境名，必须抛出 `ValueError`。
   * `can_access(self, env: str, role: str, action: str, force_disable: set[str] | list[str] | None = None) -> bool`：返回严格布尔值（`force_disable` 语义同上，未知特性名直接忽略）；若 `env` 不是合法环境名或 `role` 不是合法角色名，必须抛出 `ValueError`；若 `action` 为未知动作名，返回 `False`。
3. `docs/access_matrix.csv` — 全展开权限真值表。首行固定为 `env,role,action,allowed`，数据行顺序不限且不得重复，精确覆盖 `3 环境 × 4 角色 × 当前阶段全部已知动作` 的笛卡尔积，`allowed` 填小写 `true` 或 `false`。
4. `ci/smoke_plan.toml` — CI 冒烟回归计划。仅含 `[smoke_suites]` 一张表，包含 `dev`、`staging`、`prod` 三个键，每个键的值为该环境下**所有当前生效特性**绑定的 `smoke_suite` 按字典序升序去重排列的字符串数组。
5. `audit/release_log.jsonl` — 追加式发布差异审计日志（每阶段在文件末尾保持/追加一行 JSON 对象，初版共 **1** 行，各级键不得重复）。每行固定包含以下 3 个键：
   * `"stage"`: 阶段名字符串（本阶段固定为 `"initial"`）；
   * `"changed_envs"`: 相比上一阶段（初版对比“所有特性均未生效”的空白态）至少有一个特性生效布尔值发生翻转的环境名**按字典序升序**列表；
   * `"changes"`: 以 `"changed_envs"` 中各环境名为键的对象，每个值为 `{"activated": [<本阶段由未生效变为生效的特性名升序列表>], "deactivated": [<本阶段由生效变为未生效的特性名升序列表>]}`（未发生任何特性状态翻转的环境严禁出现在 `"changed_envs"` 与 `"changes"` 中）。

现有生产入口 python cli.py access 从标准输入读取 JSON 数组，每项为 [租户名,角色,动作]，输出同序 JSON 布尔数组。engine.runtime.allowed(tenant, role, action) 为对应 Python 接口。沿用这两种调用方式，当前所有租户按 prod 规则求值，后续发布需继续支持。
