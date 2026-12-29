# ollama-zh — Ollama Windows 桌面客户端简体中文汉化工具

为 **Ollama Windows 桌面客户端**（`ollama app.exe`）提供简体中文界面的非官方工具。
采用**内存级实时补丁**方案：不修改磁盘上的 `ollama app.exe`，官方数字签名保持有效，可在开启 **Windows 11 Smart App Control（智能应用控制）** 的电脑上直接运行。

> 非官方社区项目，与 Ollama 官方无隶属或背书关系。Ollama 名称与商标归其各自所有者所有。

## 特性

- **不改官方二进制**：仅在启动时于内存中修补内嵌前端字符串并定位写入，磁盘文件与 Authenticode 签名不变。
- **Smart App Control 友好**：不注入未签名 DLL，运行 Python 脚本版本不会被 SAC 拦截。
- **界面 + 托盘汉化**：覆盖侧边栏、对话、设置、模型页面与系统托盘菜单。
- **一键还原**：内存补丁不写盘，直接通过官方快捷方式启动 `ollama app.exe` 即为原版英文界面。
- **外置词典 `zh-CN.json`**：词条可自由修改，也可在 GUI 中一键编辑。

## 环境要求

- Windows 10 / Windows 11（64 位）
- 已安装 Ollama Windows 桌面客户端
- **Python 3.10 或更高版本**（推荐从 [python.org](https://www.python.org/downloads/) 安装，安装时勾选 **Add python.exe to PATH**，自带 tkinter）

## 快速开始

1. 下载本仓库（`Code` -> `Download ZIP`，或 Releases 页面压缩包）并解压到任意目录（路径不要放在需要管理员权限的系统目录）。
2. 日常使用（二选一）：
   - 双击 **`启动汉化工具.cmd`** 打开图形界面，点击“一键汉化并启动”或“创建桌面中文快捷方式”。
   - 双击 **`直接汉化启动.cmd`**：不显示窗口，直接在后台打内存补丁并启动中文 Ollama。
3. 之后日常使用桌面上的 **`Ollama（中文）`** 快捷方式即可。

### 恢复英文原版

内存补丁不会修改磁盘上的 `ollama app.exe`，因此**直接通过 Ollama 官方桌面/开始菜单快捷方式启动就是英文原版**。也可以先完全退出托盘中的 Ollama，再打开官方客户端。

### 命令行参数

```bash
python app_main.py            # 打开图形管理界面
python app_main.py --launch   # 静默为已运行或新启动的 Ollama 打内存补丁并启动
```

## 打包为独立 exe（可选）

如果你本机未开启 Smart App Control，或愿意为自编译程序放行，可用 PyInstaller 打包：

```bash
pip install pyinstaller
pyinstaller Ollama汉化工具.spec
```

生成的 `dist/Ollama汉化工具.exe` 会内嵌 `zh-CN.json` 和 `app.ico`。在 Smart App Control 强制模式下，未签名的自编译 exe 可能被系统阻止，建议直接使用 Python 脚本版本。

## 开发与贡献

- 修改翻译：直接编辑根目录 `zh-CN.json`，或在图形界面点击“编辑汉化词典”。
- 适配新版本上下文审查：见 [`tools/README.md`](tools/README.md)。仓库**不包含** Ollama 官方前端 bundle，可通过脚本从本机安装自动提取用于审查。
- 欢迎提交 Issue 反馈漏翻、错翻或新版兼容问题，也欢迎提交 Pull Request 改进词典。

## 免责声明

本工具按“现状”免费提供，仅供学习交流。内存补丁行为随 Ollama 客户端版本更新可能失效或需要调整词条。使用前请自行评估风险。

## 许可证

本项目代码与词典译文采用 [MIT License](LICENSE) 开源。`tools/ref_dict.json` 参考映射与 Ollama 前端原文版权归原权利人所有。
