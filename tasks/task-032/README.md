# D5 · Python CLI 工具库与构建流水线串行传播

出题人 lcdmiku。已完成基线测试，待组员交叉复核。本页及 validation/ 仅供出题与审核使用。

[第一阶段](steps/initial/instruction.md) → [1.1.0 发版变更通知](steps/revision/instruction.md)

初始阶段在草稿代码仓基础上完成 `1.0.0` 版 `data-clean` 命令行工具（默认输出 `csv`，支持 `--format csv|jsonl` 与 `--version`），补齐 `tests/test_cleaner.py` 单元测试、`pyproject.toml`、`ci/pipeline.toml` 以及记录 `src/` 下全部 `.py` 真实字节哈希的 `release/manifest.json`。修订阶段要求将命令名改为 `dclean`、默认输出格式切换为 `jsonl`（保留 `--format csv`）并升级至 `1.1.0`。

验收器同时执行隐藏动态黑盒输入测试、单测反篡改校验、CI 流水线三阶段命令实跑与 `src/` 文件真实字节 SHA-256 核对，全部一致得 1 分。
