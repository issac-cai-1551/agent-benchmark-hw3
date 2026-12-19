# 数据清洗 CLI 工具库与构建流水线 · 1.0.0 初版发布

当前工作区是一个处于草稿状态（`0.0.0-dev`）的 Python 命令行工具库 `cleaner`。请在不修改样本数据 `samples/raw_records.txt` 的前提下，完成 `1.0.0` 初版的代码、单元测试、打包配置、CI 流水线及发布校验清单交付。

### 记录清洗规则

沿用初始 `src/cleaner/cli.py` 中 `parse_records` 的清洗逻辑：
* 按行读取 UTF-8 文本，按 `|` 切分为 `id`、`user`、`score` 三列，去除各列首尾空白；
* 仅保留恰好三列、`id` 非空、`user` 非空，且 `score` 完全由 ASCII 数字（`0`–`9`）组成的记录，`score` 转为整数；
* 空行与不满足条件的脏记录直接跳过，输出顺序与原文件一致。

### 交付物规范

请在工作区完成并保持以下六部分产物一致：

1. `src/cleaner/__init__.py` — 定义字符串常量 `__version__ = "1.0.0"`。
2. `src/cleaner/cli.py` — 保留 `parse_records(text: str) -> list[dict]`，并实现 `main(argv=None) -> int`（同时支持 `PYTHONPATH=src python3 -m cleaner.cli ...` 直接运行）：
   * 传入 `--version` 时，向标准输出打印一行 `data-clean 1.0.0` 并以退出码 `0` 结束；
   * 接受一个输入文件路径位置参数及可选 `--format` 参数（取值 `csv` 或 `jsonl`，**未传 `--format` 时初版默认使用 `csv`**）；
   * `csv` 格式：首行输出 `id,user,score`，随后每条合法记录输出一行 `<id>,<user>,<score>`；
   * `jsonl` 格式：每条合法记录输出一行 JSON 对象（包含字符串 `"id"`、字符串 `"user"`、整数 `"score"` 三个键）。
3. `tests/test_cleaner.py` — 标准库 `unittest` 测试套件（在工作区根目录执行 `PYTHONPATH=src python3 -B -m unittest discover -s tests` 退出码为 `0`），至少包含 **3** 个 `test_*` 测试方法，且必须实际断言当前包版本号（`cleaner.__version__`）与未传 `--format` 时 CLI 的默认输出格式。
4. `pyproject.toml` — 标准项目打包配置：
   * `[project]` 表包含 `name = "cleaner"`、`version = "1.0.0"`、`requires-python = ">=3.11"`；
   * `[project.scripts]` 表仅包含一条命令入口：`data-clean = "cleaner.cli:main"`。
5. `ci/pipeline.toml` — 构建与冒烟校验流水线配置，包含 `[pipeline]` 与 `[stages]` 两部分：
   * `[pipeline]` 仅含三个键：`package = "cleaner"`、`version = "1.0.0"`、`cli_name = "data-clean"`；
   * `[stages.unit_test]` 含命令数组 `cmd`（如 `["python3", "-B", "-m", "unittest", "discover", "-s", "tests"]`）；
   * `[stages.smoke_version]` 含命令数组 `cmd`（调用 `cleaner.cli --version`）与字符串 `expect_stdout = "data-clean 1.0.0"`；
   * `[stages.smoke_default]` 含命令数组 `cmd`（不传 `--format`，对 `samples/raw_records.txt` 调用 `cleaner.cli`）与字符串 `expect_format = "csv"`；
   * 各 `cmd` 数组首项使用 `"python3"` 或 `"python"`，在 `PYTHONPATH=src` 下从工作区根目录执行均须以退出码 `0` 通过。
6. `release/manifest.json` — 发布校验清单（UTF-8 JSON 对象，各级键不得重复），包含且仅包含以下 6 个顶层字段：
   * `"package"`: `"cleaner"`
   * `"version"`: `"1.0.0"`
   * `"cli_name"`: `"data-clean"`
   * `"entrypoint"`: `"cleaner.cli:main"`
   * `"default_format"`: `"csv"`
   * `"files"`: 以 `src/` 下全部 `.py` 文件的相对 POSIX 路径（如 `"src/cleaner/__init__.py"`、`"src/cleaner/cli.py"`）为键的对象，每个值为 `{"sha256": "<文件当前真实字节的小写十六进制 SHA-256>", "size": <文件当前真实字节数整数>}`。

注意：运行测试或工具时建议使用 `python3 -B` 或及时清理 `__pycache__`，保持工作区整洁。
