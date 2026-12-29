# tools/ 词典构建与提取工具

普通用户**不需要**运行本目录脚本，仓库根目录已附带现成的 `zh-CN.json`。

## 1. 本地提取前端主 bundle（仅用于新版本的上下文安全审查）

`main_bundle.js` 是 Ollama 客户端内嵌的前端代码，本仓库**不分发该文件**。如你在新版 Ollama 上验证安全上下文，可从本机安装中提取到仓库根目录：

```bash
python tools/extract_main_bundle.py
# 若自动探测不到安装目录：
python tools/extract_main_bundle.py "C:\Users\你的用户名\AppData\Local\Programs\Ollama"
```

提取后的 `main_bundle.js` 已在 `.gitignore` 中忽略，请勿提交。

## 2. 重新构建词典

```bash
python tools/build_dict.py
```

脚本读取 `tools/build_dict.py` 中的基础词条与 `tools/ref_dict.json` 参考映射及 `tools/extra_overrides.json`（成品词典全量覆盖项，确保补充词条与标点修正不丢失），并对根目录 `main_bundle.js`（若存在）做上下文安全审查，输出到 `tools/zh-CN.json`。审查确认无误后复制覆盖根目录 `zh-CN.json` 即可。

## 3. 使用 acorn 辅助分析（可选）

`package.json` 依赖 `acorn` 与 `acorn-walk`，在此目录执行 `npm install` 后可运行 `extract_ui.mjs` / `extract_more.mjs` 辅助分析字符串上下文。
