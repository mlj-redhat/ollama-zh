"""
Ollama 桌面端 (ollama app.exe) 原地无损汉化引擎。
原理：
1. 解析 PE 节表，扫描内嵌的 Go embed.file 元数据，定位 app/dist/ 下 .js 与 index.html 的精确字节区间。
2. 使用 js_lexer 精确扫描字符串字面量与模板片段，按词典替换，不触碰代码标识符、正则或枚举值。
3. 替换后的 UTF-8 字节流末尾用注释填充至与原始文件完全相等的字节长度，不改动 Go embed 的任何指针和长度。
4. 附加：利用 index.html 注释中的预留空间存放中文托盘菜单文字，修改 Go 侧唯一 LEA/MOV 引用，汉化系统托盘菜单。
"""
import json
import re
import struct
from pathlib import Path

from js_lexer import scan_js_strings, encode_js_string
from rules import is_ui_context, DANGER_PROP_RE

BACKUP_SUFFIX = ".official.bak"

TRAY_ITEMS = [
    (b"Open Ollama", b"\x00ZH_TRAY_OPEN\x00", "打开 Ollama"),
    (b"Quit Ollama", b"\x00ZH_TRAY_QUIT\x00", "退出 Ollama"),
]


def load_dictionary(dict_path=None):
    if dict_path is None:
        dict_path = Path(__file__).resolve().parent / "zh-CN.json"
    data = json.loads(Path(dict_path).read_text(encoding="utf-8"))
    return {
        "exact": data.get("exact", {}),
        "ui_only": data.get("ui_only", {}),
        "template_parts": data.get("template_parts", {}),
        "template_regex": data.get("template_regex", []),
    }


def _parse_pe_sections(data):
    pe_off = struct.unpack_from("<I", data, 0x3C)[0]
    if data[pe_off:pe_off + 4] != b"PE\x00\x00":
        raise ValueError("不是有效的 PE 可执行文件")
    num_sections = struct.unpack_from("<H", data, pe_off + 6)[0]
    opt_size = struct.unpack_from("<H", data, pe_off + 20)[0]
    sec_off = pe_off + 24 + opt_size
    image_base = struct.unpack_from("<Q", data, pe_off + 24 + 24)[0]
    sections = []
    for i in range(num_sections):
        s = data[sec_off + i * 40: sec_off + (i + 1) * 40]
        vsize, va, rsize, rptr = struct.unpack_from("<IIII", s, 8)
        sections.append((va, rsize, rptr))
    return image_base, sections


def find_embedded_files(data):
    """返回 {name: (data_offset, data_length)}，仅包含 .js / .html 文本资源"""
    image_base, sections = _parse_pe_sections(data)

    def off_to_va(off):
        for va, rsize, rptr in sections:
            if rptr <= off < rptr + rsize:
                return image_base + va + (off - rptr)
        return None

    def va_to_off(v):
        for va, rsize, rptr in sections:
            if image_base + va <= v < image_base + va + rsize:
                return rptr + (v - image_base - va)
        return None

    result = {}
    for m in re.finditer(rb"app/dist/", data):
        noff = m.start()
        nva = off_to_va(noff)
        if not nva:
            continue
        needle = struct.pack("<Q", nva)
        pos = data.find(needle)
        while pos != -1:
            if pos % 8 == 0 and pos + 40 <= len(data):
                nlen, dptr, dlen = struct.unpack_from("<QQQ", data, pos + 8)
                if 9 <= nlen <= 120 and 0 < dlen < 30_000_000:
                    doff = va_to_off(dptr)
                    if doff is not None and doff + dlen <= len(data):
                        name_bytes = data[noff:noff + nlen]
                        if re.fullmatch(rb"app/dist/[a-zA-Z0-9_\-./]+", name_bytes):
                            name = name_bytes.decode("ascii")
                            if name.endswith(".js") or name.endswith(".html"):
                                result[name] = (doff, dlen)
            pos = data.find(needle, ((pos // 8) + 1) * 8)
    return result


def patch_js_source(code, dic, use_ui_only=True):
    """返回 (新代码字符串, 替换次数)"""
    exact = dic["exact"]
    ui_only = dic["ui_only"] if use_ui_only else {}
    template_parts = dic["template_parts"] if use_ui_only else {}
    edits_count = 0

    # 1. 先处理带复杂变量的模板整体正则替换
    for pat, repl in dic["template_regex"]:
        code, n = re.subn(pat, repl, code)
        edits_count += n

    # 2. 快速预检：若文本中一个候选 key 都不存在，直接返回
    tokens = scan_js_strings(code)
    for t in tokens:
        kind = t["kind"]
        val = t["value"]
        if kind in ("string", "template_quasi"):
            q = t["quote"]
            new_val = None
            if val in exact:
                if not DANGER_PROP_RE.search(t["prev"].rstrip()):
                    new_val = exact[val]
            elif val in ui_only and is_ui_context(t["prev"]):
                new_val = ui_only[val]

            if new_val is not None and new_val != val:
                if kind == "template_quasi":
                    new_text = "`" + new_val.replace("\\", "\\\\").replace("`", "\\`").replace("${", "\\${") + "`"
                else:
                    new_text = encode_js_string(new_val, q)
                t["_new"] = new_text
                edits_count += 1
        elif kind == "template_part" and val in template_parts:
            new_val = template_parts[val].replace("\\", "\\\\").replace("`", "\\`").replace("${", "\\${")
            if new_val != val:
                t["_new"] = new_val
                edits_count += 1

    targets = [t for t in tokens if "_new" in t]
    if not targets:
        return code, edits_count

    targets.sort(key=lambda t: t["start"], reverse=True)
    res = []
    prev_end = len(code)
    for t in targets:
        res.append(code[t["end"]:prev_end])
        res.append(t["_new"])
        prev_end = t["start"]
    res.append(code[:prev_end])
    res.reverse()
    return "".join(res), edits_count


def _fit_length(original_bytes: bytes, new_bytes: bytes, is_html=False, extra_block: bytes = b"") -> bytes:
    """将 new_bytes + 填充（含 extra_block）精确填充到 original_bytes 的字节长度"""
    orig_len = len(original_bytes)
    if len(new_bytes) + len(extra_block) > orig_len:
        raise ValueError(f"翻译后字节数超过原文件大小 ({orig_len})")

    pad_needed = orig_len - len(new_bytes) - len(extra_block)
    if pad_needed == 0 and not extra_block:
        return new_bytes

    if is_html:
        # extra_block 放在 HTML 注释内部
        if pad_needed >= 7 + len(extra_block):
            inner = extra_block + b"-" * (pad_needed - 7 - len(extra_block))
            pad = b"<!--" + inner + b"-->"
        else:
            # extra_block 直接以注释形式追加
            combined = extra_block
            rest = pad_needed - len(combined)
            if rest >= 7:
                pad = combined + b"<!--" + b"-" * (rest - 7) + b"-->"
            else:
                pad = combined + b" " * max(0, rest)
    else:
        # JS 块注释：\n/* (3) + */ (2) = 5 字节开销
        content = extra_block
        if pad_needed >= 5 + len(content):
            pad = b"\n/*" + content + b"-" * (pad_needed - 5 - len(content)) + b"*/"
        else:
            pad = b" " * pad_needed

    result = new_bytes + pad
    if len(result) != orig_len:
        if len(result) < orig_len:
            result += b" " * (orig_len - len(result))
        else:
            raise RuntimeError("内部错误：填充长度溢出")
    return result


def patch_tray_menu(buf: bytearray, tray_offsets: dict):
    """
    修改 .text 中指向 'Open Ollama' / 'Quit Ollama' 的 LEA RDI,[rip+disp] + MOV ESI,len 指令。
    tray_offsets: {orig_bytes: (new_bytes_offset, new_bytes_len)}
    返回修改的菜单项数量。
    """
    data = bytes(buf)
    image_base, sections = _parse_pe_sections(data)
    # 定位 .text 节
    pe_off = struct.unpack_from("<I", data, 0x3C)[0]
    num_sections = struct.unpack_from("<H", data, pe_off + 6)[0]
    opt_size = struct.unpack_from("<H", data, pe_off + 20)[0]
    sec_off = pe_off + 24 + opt_size
    text_rptr = text_rsize = None
    for i in range(num_sections):
        s = data[sec_off + i * 40: sec_off + (i + 1) * 40]
        if s[:5] == b".text":
            _, _, text_rsize, text_rptr = struct.unpack_from("<IIII", s, 8)
            break
    if text_rptr is None:
        return 0

    def off_to_va(off):
        for va, rsize, rptr in sections:
            if rptr <= off < rptr + rsize:
                return image_base + va + (off - rptr)
        return None

    count = 0
    for orig_str, (new_off, new_len) in tray_offsets.items():
        soff = data.find(orig_str)
        if soff == -1:
            continue
        sva = off_to_va(soff)
        if sva is None:
            continue
        new_va = off_to_va(new_off)
        if new_va is None:
            continue

        end = min(text_rptr + text_rsize, len(data) - 16)
        for i in range(text_rptr, end):
            # 匹配 LEA RDI, [RIP+disp32] (48 8d 3d) 或 LEA 其他寄存器，紧跟 MOV ESI, imm32 (be xx 00 00 00)
            if data[i] == 0x48 and data[i + 1] == 0x8D and (data[i + 2] & 0xC7) == 0x05:
                disp = struct.unpack_from("<i", data, i + 3)[0]
                instr_va = off_to_va(i)
                if (instr_va + 7 + disp) & 0xFFFFFFFFFFFFFFFF == sva:
                    # 向后 8 字节内找 MOV ESI, orig_len
                    orig_len = len(orig_str)
                    expected_mov = b"\xbe" + struct.pack("<I", orig_len)
                    mov_pos = data.find(expected_mov, i + 7, i + 16)
                    if mov_pos != -1:
                        new_disp = (new_va - (instr_va + 7)) & 0xFFFFFFFF
                        buf[i + 3:i + 7] = struct.pack("<I", new_disp)
                        buf[mov_pos + 1:mov_pos + 5] = struct.pack("<I", new_len)
                        count += 1
    return count


def patch_exe_bytes(original_data: bytes, dict_path=None, progress_cb=None, tray_zh=True):
    dic = load_dictionary(dict_path)
    files = find_embedded_files(original_data)
    if not files:
        raise RuntimeError("未能在可执行文件中找到内嵌前端资源 (app/dist)，请确认选择了 ollama app.exe。")

    buf = bytearray(original_data)
    total_edits = 0
    patched_files = []
    main_name = None

    # 优先处理 index.html 写入托盘占位块（之后统一回填真实偏移字符串）
    tray_offsets = {}

    # 对主 bundle 等文件排序
    items = sorted(files.items(), key=lambda kv: -kv[1][1])
    exact_keys = list(dic["exact"].keys())
    total_count = len(items)

    # 第一轮：先处理 JS
    html_targets = []
    for idx, (name, (off, length)) in enumerate(items):
        if progress_cb:
            progress_cb(idx, total_count, name)
        orig_slice = bytes(buf[off:off + length])

        if name.endswith(".html"):
            html_targets.append((name, off, length, orig_slice))
            continue

        # 业务文件特征：包含 ollama-js 或 /api/v1/settings 才启用 ui_only/模板替换
        is_biz = (b"ollama-js" in orig_slice) or (b"/api/v1/settings" in orig_slice)
        if not is_biz:
            # 非业务 JS 做快速预检：是否含有任一 exact key 的字面子串
            orig_text_peek = orig_slice.decode("utf-8", errors="ignore")
            if not any(k in orig_text_peek for k in exact_keys):
                continue
            use_ui_only = False
        else:
            use_ui_only = True

        orig_text = orig_slice.decode("utf-8")
        new_text, n_edits = patch_js_source(orig_text, dic, use_ui_only=use_ui_only)
        if n_edits == 0 or new_text == orig_text:
            continue

        new_bytes = new_text.encode("utf-8")
        try:
            final_bytes = _fit_length(orig_slice, new_bytes, is_html=False)
            buf[off:off + length] = final_bytes
            total_edits += n_edits
            patched_files.append(f"{name} ({n_edits}处, 余{len(orig_slice)-len(new_bytes)}B)")
        except ValueError:
            # 降级：仅应用 exact
            new_text2, n_edits2 = patch_js_source(orig_text, {"exact": dic["exact"], "ui_only": {}, "template_parts": {}, "template_regex": dic["template_regex"]}, use_ui_only=False)
            new_bytes2 = new_text2.encode("utf-8")
            try:
                final_bytes = _fit_length(orig_slice, new_bytes2, is_html=False)
                buf[off:off + length] = final_bytes
                total_edits += n_edits2
                patched_files.append(f"{name} (精简模式 {n_edits2}处)")
            except ValueError:
                pass

    # 第二轮：处理 index.html 与托盘菜单预留区
    tray_done = 0
    for name, off, length, orig_slice in html_targets:
        new_text = orig_slice.decode("utf-8").replace('<html lang="en"', '<html lang="zh-CN"')
        # 清理 HTML 内嵌 <script> 中的 // 单行开发注释，腾出空间存放汉化附加数据
        new_text = new_text.replace("</head>", "<style>button{white-space:nowrap!important}</style></head>")
        if tray_zh:
            new_text = re.sub(r'(?m)^\s*//[^\r\n]*\r?\n', '', new_text)
        new_bytes = new_text.encode("utf-8")

        # 在 HTML 注释开头预留带唯一标记的托盘文字（每个预留 64 字节固定槽位，方便回填）
        if tray_zh:
            slots_info = []
            extra_parts = []
            cursor_base = 0  # extra_block 内部相对偏移，后面统一计算绝对偏移
            for orig_str, marker, zh in TRAY_ITEMS:
                zh_bytes = zh.encode("utf-8")
                # 固定槽位：marker + 32 字节内容区（不足补 \x00），总长度可预先精确计算
                slot_bytes = marker + zh_bytes + b"\x00" * (32 - len(zh_bytes))
                # marker 长度固定
                rel_pos_of_text = cursor_base + len(marker)
                extra_parts.append(slot_bytes)
                slots_info.append((orig_str, len(marker), rel_pos_of_text, len(zh_bytes)))
                cursor_base += len(slot_bytes)
            extra_block = b"".join(extra_parts)
        else:
            extra_block = b""

        try:
            final_bytes = _fit_length(orig_slice, new_bytes, is_html=True, extra_block=extra_block)
        except ValueError:
            final_bytes = _fit_length(orig_slice, new_bytes, is_html=True)

        buf[off:off + length] = final_bytes

        # 现在从 buf 中直接搜索唯一 marker 定位中文串的绝对文件偏移
        if tray_zh:
            for orig_str, marker, _ in TRAY_ITEMS:
                mpos = bytes(buf).find(marker, off, off + length)
                if mpos != -1:
                    text_start = mpos + len(marker)
                    # 从该位置读取直到 \x00 的字节即中文串
                    end_zero = bytes(buf).find(b"\x00", text_start, text_start + 40)
                    if end_zero != -1:
                        tray_offsets[orig_str] = (text_start, end_zero - text_start)

    if tray_zh and tray_offsets:
        tray_done = patch_tray_menu(buf, tray_offsets)

    stats = {
        "total_edits": total_edits,
        "patched_file_count": len(patched_files),
        "patched_files_sample": patched_files[:10],
        "tray_menus_patched": tray_done,
    }
    return bytes(buf), stats


def is_already_patched(exe_path):
    p = Path(exe_path)
    if not p.exists():
        return False
    data = p.read_bytes()
    markers = ["新建对话".encode("utf-8"), "允许局域网访问".encode("utf-8"), "思考模式".encode("utf-8")]
    return sum(1 for m in markers if m in data) >= 2
