# -*- coding: utf-8 -*-
"""
从本机已安装的 Ollama 桌面客户端 (ollama app.exe) 中提取内嵌主前端 JS bundle，
输出到仓库根目录 main_bundle.js（已在 .gitignore 中忽略，请勿提交到公开仓库）。

用法：
    python tools/extract_main_bundle.py [ollama安装目录或ollama app.exe路径]
"""
import sys
from pathlib import Path

TOOLS_DIR = Path(__file__).resolve().parent
ROOT = TOOLS_DIR.parent
sys.path.insert(0, str(ROOT))

from patcher import find_embedded_files
from sys_utils import find_ollama_dir


def main():
    manual = sys.argv[1] if len(sys.argv) > 1 else None
    app_dir = find_ollama_dir(manual)
    if not app_dir:
        raise SystemExit("未找到 Ollama 安装目录，请手动传入：python tools/extract_main_bundle.py <目录>")
    exe = Path(app_dir)
    if exe.is_dir():
        exe = exe / "ollama app.exe"
    data = exe.read_bytes()
    files = find_embedded_files(data)
    js_items = [(name, meta) for name, meta in files.items() if name.endswith(".js")]
    if not js_items:
        raise SystemExit(f"未在 {exe} 中找到内嵌 JS 资源")
    name, (off, length) = max(js_items, key=lambda kv: kv[1][1])
    out = ROOT / "main_bundle.js"
    out.write_bytes(data[off:off + length])
    print(f"已从 {exe} 提取 {name} -> {out} ({length:,} 字节)")


if __name__ == "__main__":
    main()
