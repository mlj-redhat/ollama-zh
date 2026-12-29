"""字符串替换的上下文安全判定规则"""
import re

UI_PROP_RE = re.compile(
    r'(?:\b(?:children|title|label|placeholder|description|tooltip|alt|idleLabel|progressLabel|text|heading|subtitle)|["\']aria-label["\'])\s*:\s*$'
)
DANGER_PROP_RE = re.compile(
    r'(?:\b(?:className|id|key|type|path|to|href|method|role|rel|target|variant|size|format|field|prop|strategy|color)\s*:\s*|["\']data-[^"\']*["\']\s*:\s*)$'
)


def is_ui_context(prev):
    prev_stripped = prev.rstrip()
    if UI_PROP_RE.search(prev_stripped):
        return True
    if DANGER_PROP_RE.search(prev_stripped):
        return False
    if re.search(r'\bchildren\s*:\s*\[[^\]]*$', prev_stripped):
        return True
    if prev_stripped.endswith("?") or prev_stripped.endswith(":"):
        window = prev[-130:]
        if re.search(r'(?:\b(?:children|title|label|placeholder|description|tooltip|alt|idleLabel)|["\']aria-label["\'])\s*:', window):
            return True
        if '?' in prev_stripped[-60:] and not re.search(r'===?|!==?|\?\?', prev_stripped[-6:]):
            return True
    return False
