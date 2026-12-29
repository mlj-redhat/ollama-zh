"""
轻量级、健壮的 JavaScript 词法扫描器（基于状态栈，支持嵌套模板字符串）。
用于精确定位代码中的字符串字面量与模板字符串静态片段，避开注释和正则字面量。
"""
import re

_KEYWORDS_BEFORE_REGEX = {
    "return", "typeof", "instanceof", "in", "of", "new", "delete", "void",
    "throw", "case", "do", "else", "yield", "await",
}

_MULTI_OPS = (
    "===", "!==", ">>>", "**=", "&&=", "||=", "??=", "...", "=>",
    "==", "!=", "<=", ">=", "&&", "||", "??", "++", "--", "+=", "-=",
    "*=", "/=", "%=", "<<", ">>",
)


def _decode_escape(src, i, n):
    if i + 1 >= n:
        return "\\", i + 1
    c = src[i + 1]
    simple = {"n": "\n", "r": "\r", "t": "\t", "b": "\b", "f": "\f", "v": "\v", "0": "\0"}
    if c in simple:
        return simple[c], i + 2
    if c == "\n":
        return "", i + 2
    if c == "\r":
        if i + 2 < n and src[i + 2] == "\n":
            return "", i + 3
        return "", i + 2
    if c == "x" and i + 3 < n:
        try:
            return chr(int(src[i + 2:i + 4], 16)), i + 4
        except ValueError:
            return "x", i + 2
    if c == "u":
        if i + 2 < n and src[i + 2] == "{":
            end = src.find("}", i + 3)
            if end != -1:
                try:
                    return chr(int(src[i + 3:end], 16)), end + 1
                except ValueError:
                    pass
        elif i + 5 < n:
            try:
                return chr(int(src[i + 2:i + 6], 16)), i + 6
            except ValueError:
                pass
    return c, i + 2


def scan_js_strings(code):
    """
    返回字符串 token 列表：
    - kind="string" / "template_quasi"：start/end 包含引号或首尾反引号，可直接整体替换。
    - kind="template_part"：带 ${} 表达式的模板字符串中的静态片段，start/end 为片段内容（不含定界符）。
    每项含 prev（该 token 之前最近的非空白代码片段，最多 80 字符），用于上下文判定。
    """
    out = []
    i = 0
    n = len(code)
    # stack 元素："template" 表示处于模板文本模式（遇到 ${ 会压入 "brace" 并回到代码模式），
    # "brace" 表示处于 ${ ... } 代码模式（遇到匹配的 } 弹栈并回到 "template"）
    stack = []  # 元素为 ["template", has_expr_bool] 或 ["brace", depth_int]
    prev_token = None

    while i < n:
        in_template_text = bool(stack) and stack[-1][0] == "template"

        if in_template_text:
            frame = stack[-1]
            seg_start = i
            buf = []
            while i < n:
                ch = code[i]
                if ch == "\\":
                    decoded, ni = _decode_escape(code, i, n)
                    buf.append(decoded)
                    i = ni
                    continue
                if ch == "`":
                    if frame[1]:
                        out.append({"start": seg_start, "end": i, "quote": "`", "value": "".join(buf), "kind": "template_part"})
                    else:
                        out.append({"start": seg_start - 1, "end": i + 1, "quote": "`", "value": "".join(buf), "kind": "template_quasi"})
                    i += 1
                    stack.pop()
                    prev_token = "str"
                    break
                if ch == "$" and i + 1 < n and code[i + 1] == "{":
                    out.append({"start": seg_start, "end": i, "quote": "`", "value": "".join(buf), "kind": "template_part"})
                    frame[1] = True
                    stack.append(["brace", 0])
                    i += 2
                    prev_token = "{"
                    break
                buf.append(ch)
                i += 1
            continue

        # 代码模式（普通代码 或 ${ ... } 内部）
        c = code[i]
        if c in " \t\r\n":
            i += 1
            continue

        if c == "/" and i + 1 < n:
            if code[i + 1] == "/":
                nl = code.find("\n", i + 2)
                i = n if nl == -1 else nl + 1
                continue
            if code[i + 1] == "*":
                end = code.find("*/", i + 2)
                i = n if end == -1 else end + 2
                continue

        if c in ('"', "'"):
            q = c
            start = i
            i += 1
            buf = []
            while i < n:
                ch = code[i]
                if ch == "\\":
                    decoded, ni = _decode_escape(code, i, n)
                    buf.append(decoded)
                    i = ni
                    continue
                if ch == q:
                    i += 1
                    break
                if ch in "\r\n":
                    break
                buf.append(ch)
                i += 1
            out.append({"start": start, "end": i, "quote": q, "value": "".join(buf), "kind": "string"})
            prev_token = "str"
            continue

        if c == "`":
            stack.append(["template", False])
            i += 1
            continue

        if c == "{":
            if stack and stack[-1][0] == "brace":
                stack[-1][1] += 1
            i += 1
            prev_token = "{"
            continue

        if c == "}":
            if stack and stack[-1][0] == "brace":
                d = stack[-1][1]
                if d == 0:
                    stack.pop()  # 弹出 ["brace", 0]，露出下面的 ["template", True]
                    i += 1
                    prev_token = "}"
                    continue
                else:
                    stack[-1][1] = d - 1
            i += 1
            prev_token = "}"
            continue

        if c == "/":
            is_regex = False
            if prev_token is None:
                is_regex = True
            elif prev_token in ("(", "[", "{", ",", ";", ":", "=", "==", "===", "!=", "!==", "?", "!", "&&", "||", "??", "+", "-", "*", "%", "&", "|", "^", "~", "=>", "return"):
                is_regex = True
            elif prev_token in _KEYWORDS_BEFORE_REGEX:
                is_regex = True
            if is_regex:
                i += 1
                in_class = False
                while i < n:
                    ch = code[i]
                    if ch == "\\":
                        i += 2
                        continue
                    if ch in "\r\n":
                        break
                    if ch == "[":
                        in_class = True
                    elif ch == "]":
                        in_class = False
                    elif ch == "/" and not in_class:
                        i += 1
                        break
                    i += 1
                while i < n and code[i].isalpha():
                    i += 1
                prev_token = "regex"
                continue
            else:
                prev_token = "/"
                i += 1
                continue

        if c.isalnum() or c in "_$" or ord(c) > 127:
            j = i + 1
            while j < n and (code[j].isalnum() or code[j] in "_$" or ord(code[j]) > 127):
                j += 1
            prev_token = code[i:j]
            i = j
            continue

        matched = None
        for op in _MULTI_OPS:
            if code.startswith(op, i):
                matched = op
                break
        prev_token = matched if matched else c
        i += len(prev_token)

    # 填充 prev 上下文字段
    # 按 start 排序，注意模板片段与普通字符串按位置有序
    out.sort(key=lambda x: x["start"])
    for idx, tok in enumerate(out):
        # 往前取 100 字符原文（足够做属性/三元上下文判断）
        tok["prev"] = code[max(0, tok["start"] - 100):tok["start"]]
    return out


def encode_js_string(value, quote='"'):
    if quote == '"':
        return '"' + value.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n").replace("\r", "\\r").replace("\t", "\\t") + '"'
    elif quote == "'":
        return "'" + value.replace("\\", "\\\\").replace("'", "\\'").replace("\n", "\\n").replace("\r", "\\r").replace("\t", "\\t") + "'"
    else:
        return "`" + value.replace("\\", "\\\\").replace("`", "\\`").replace("${", "\\${") + "`"
