# 兼容矩阵规则
- lock.json 的 packages 对象记录 requirements.txt 中每个包名到版本的映射。
- 兼容约束：当 numpy 版本不低于 2.0 时，pandas 必须升级到 2.1.4，并且 lock.json 的 meta 中加入 python_requires 字段，值为 >=3.10；numpy 低于 2.0 时不得出现 python_requires 字段，此时 meta 可省略或为空对象 {}。
- 不要修改输入文件。
