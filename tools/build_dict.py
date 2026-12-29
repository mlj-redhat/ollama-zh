"""
生成汉化词典 zh-CN.json，并对词条在真实 JS bundle 中的上下文做安全审查。
"""
import json
import re
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))
if (BASE.parent / "js_lexer.py").is_file() and str(BASE.parent) not in sys.path:
    sys.path.insert(0, str(BASE.parent))
from js_lexer import scan_js_strings

# 精确匹配词条（完整句子、完整 UI 短语，基本不会用作代码逻辑 key）
EXACT = {
    # 基础对话与侧边栏
    "New Chat": "新建对话",
    "New chat": "新建对话",
    "Chat not found": "未找到对话",
    "Error loading chat": "加载对话失败",
    "Error loading chats": "加载对话列表失败",
    "Loading chat...": "正在加载对话...",
    "Send a message": "发送消息",
    "Press ESC to cancel editing": "按 ESC 取消编辑",
    "This model does not support images": "此模型不支持图片",
    "Upload multiple files": "上传多个文件",
    "Drop files here or paste from clipboard to add them to your message": "将文件拖到此处或从剪贴板粘贴，即可添加到消息中",
    "File too large": "文件过大",
    "File type not supported": "不支持的文件类型",
    "Error reading file": "读取文件失败",
    "Failed to select files": "选择文件失败",
    "An error occurred while trying to open the file selection dialog. Please try again.": "打开文件选择对话框时出错，请重试。",
    "Are you sure you want to remove this chat?": "确定要删除此对话吗？",
    "Download file": "下载文件",
    "Download image": "下载图片",
    "Download table": "下载表格",
    "Failed to download image:": "下载图片失败：",
    "Failed to highlight code:": "代码高亮失败：",

    # 侧边栏/分组/日期
    "Today": "今天",
    "This week": "本周",
    "Older": "更早",

    # 通用操作反馈
    "Loading...": "加载中...",
    "Copied!": "已复制！",
    "Copy command to clipboard": "复制命令到剪贴板",
    "Something went wrong!": "出错了！",
    "Not Found": "页面未找到",
    "Unknown page": "未知页面",
    "Show Code": "显示代码",
    "Show Error": "显示错误",
    "Hide Error": "隐藏错误",
    "Thinking...": "思考中...",
    "Thought for a moment": "思考了一小会儿",
    "Search results for ": "搜索结果：",
    "Searching for ": "正在搜索：",
    "Fetch results for": "获取搜索结果：",
    "Fetching for ": "正在获取：",
    "Launch command copied.": "启动命令已复制。",

    # 模型选择
    "Find model...": "搜索模型...",
    "Select model": "选择模型",
    "Select a model": "选择一个模型",
    "Select models": "选择模型",
    "No models found": "未找到模型",
    "Recommended models": "推荐模型",
    "Downloading model": "正在下载模型",
    "Downloading…": "正在下载…",
    "Loading models…": "正在加载模型…",
    "Loading diagram...": "正在加载图表...",

    # 思考/工具/搜索模式
    "Enable think mode": "启用思考模式",
    "Disable think mode": "关闭思考模式",
    "Enable web search": "启用联网搜索",
    "Disable web search": "关闭联网搜索",
    "Web search requires authentication": "联网搜索需要登录",
    "Web search requires an Ollama account": "联网搜索需要 Ollama 账号",
    "Cloud models require authentication": "云端模型需要登录",
    "Cloud models require an Ollama account": "云端模型需要 Ollama 账号",

    # 设置页
    "Ollama account": "Ollama 账号",
    "Not connected": "未连接",
    "Auto-download updates": "自动下载更新",
    "Automatically download updates when available.": "有新版本时自动下载更新。",
    "Updates will not be downloaded automatically.": "将不会自动下载更新。",
    "Expose Ollama to the network": "允许局域网访问 Ollama",
    "Allow other devices or services to access Ollama.": "允许其他设备或服务访问 Ollama。",
    "Model location": "模型存储位置",
    "Location where models are stored.": "模型文件的存储位置。",
    "Context length": "上下文长度",
    "Context length determines how much of your conversation local LLMs can remember and use to generate responses.": "上下文长度决定了本地大语言模型能记住多少对话内容并用于生成回复。",
    "Enable Agent Mode": "启用代理模式",
    "Enable Tools Mode": "启用工具模式",
    "Enable auto mode": "启用自动模式",
    "Enable cloud models and web search.": "启用云端模型与联网搜索。",
    "Failed to load settings": "加载设置失败",
    "Failed to connect to Ollama account": "连接 Ollama 账号失败",
    "Error connecting to Ollama account:": "连接 Ollama 账号出错：",
    "Error selecting models directory:": "选择模型目录出错：",
    "Failed to get connect URL": "获取连接地址失败",
    "Failed to fetch settings": "获取设置失败",
    "Failed to update settings": "更新设置失败",
    "Failed to update cloud setting": "更新云端设置失败",
    "Failed to fetch connect URL": "获取连接地址失败",
    "Failed to disconnect user": "断开账号连接失败",
    "Failed to rename chat": "重命名对话失败",
    "Failed to connect": "连接失败",
    "Error getting connect URL:": "获取连接地址出错：",
    "The OLLAMA_NO_CLOUD environment variable is currently forcing cloud off.": "环境变量 OLLAMA_NO_CLOUD 当前强制关闭了云端功能。",
    "Reset to defaults": "恢复默认设置",
    "Use multi-turn tools to fulfill user requests": "使用多轮工具来完成用户请求",
    "Use single-turn tools to fulfill user requests": "使用单轮工具来完成用户请求",
    "No thanks, I'll use Ollama locally": "不用了，我在本地使用 Ollama",
    "Your prompt data is never logged or trained on.": "你的提示词数据不会被记录或用于训练。",
    "Your data is never logged or trained on.": "你的数据不会被记录或用于训练。",
    "Mermaid chart": "Mermaid 图表",

    # 欢迎页 / 登录引导
    "Welcome to Ollama!": "欢迎使用 Ollama！",
    "Create an account": "创建账号",
    "Create your account for access to faster, larger open models.": "创建账号以体验更快、更强的开源大模型。",
    "Sign In": "登录",
    "Sign in": "登录",
    "Sign up": "注册",
    "Sign out": "退出登录",
    "Manage": "管理",
    "Run Ollama": "运行 Ollama",
    "Run this command in your terminal to get started.": "在终端中运行以下命令开始使用。",
    "Paste it into your terminal": "粘贴到终端中运行",
    "Select and copy the command below, then paste it into your terminal.": "选择并复制下方命令，然后粘贴到终端中运行。",
    "Connect your apps": "连接你的应用",
    "Power your existing coding apps with open models": "用开源模型为你的编码应用赋能",
    "Run open models with your coding agents so you can spend less while keeping your data private.": "在你的编程助手中运行开源模型，既节省成本又保护数据隐私。",
    "Easily switch models": "轻松切换模型",
    "Swap between frontier models in one click.": "一键切换前沿大模型。",
    "Your data stays yours": "你的数据只属于你",
    "Your data stays yours.": "你的数据只属于你。",

    # Apps / Claude / ChatGPT 集成（0.40 新版）
    "Connect Claude": "连接 Claude",
    "Disconnect Claude": "断开 Claude 连接",
    "Disconnect": "断开连接",
    "Connecting Claude": "正在连接 Claude",
    "Connecting…": "正在连接…",
    "Disconnecting…": "正在断开…",
    "Connecting Claude to Ollama…": "正在将 Claude 连接到 Ollama…",
    "Claude is installed. Turn on Connect to restart it with Ollama.": "Claude 已安装。开启连接以通过 Ollama 重启它。",
    "Claude settings": "Claude 设置",
    "Claude is taking too long to connect. Check Claude and try again.": "连接 Claude 耗时过长。请检查 Claude 后重试。",
    "Claude is taking too long to launch. Check Claude and try again.": "启动 Claude 耗时过长。请检查 Claude 后重试。",
    "Claude is taking too long to launch. Check Claude and try again.": "启动 Claude 耗时过长。请检查 Claude 后重试。",
    "Finish installing Claude. Ollama will connect it automatically.": "请完成 Claude 的安装，Ollama 将自动连接它。",
    "Ollama is downloading the Claude installer…": "Ollama 正在下载 Claude 安装程序…",
    "Ollama could not connect to Claude.": "Ollama 无法连接到 Claude。",
    "Start Claude": "启动 Claude",
    "Restart Claude": "重启 Claude",
    "Restarting Claude will stop any running task.": "重启 Claude 将中断任何正在运行的任务。",
    "Restart Claude Desktop to use Ollama? Any running task will stop.": "重启 Claude Desktop 以使用 Ollama？任何正在运行的任务都将中断。",
    "Start or restart Claude to apply model changes before changing auto mode.": "在更改自动模式前，请启动或重启 Claude 以应用模型更改。",
    "Restoring Claude’s usual connection…": "正在恢复 Claude 的原有连接…",
    "Let Claude decide when to ask before making changes.": "让 Claude 自行决定在修改前何时询问你。",
    "Easily access Ollama models in your Claude": "在 Claude 中轻松使用 Ollama 模型",
    "Choose which Ollama model Claude uses for each model option.": "为每个模型选项指定 Claude 使用的 Ollama 模型。",
    "Ollama automatically routes Claude models for you. Open settings in Ollama to update which models are used by Claude Desktop.": "Ollama 会为你自动路由 Claude 模型。在 Ollama 设置中可更新 Claude Desktop 使用的模型。",
    "Example Claude model mappings in Ollama settings": "Ollama 设置中的 Claude 模型映射示例",
    "Retry disconnect": "重试断开连接",
    "Retry saving progress": "重试保存进度",
    "Ollama couldn’t save your progress. Please try again.": "Ollama 无法保存你的进度，请重试。",
    "Saving your progress…": "正在保存你的进度…",
    "Retry": "重试",
    "Try again": "重试",
    "Checking integrations…": "正在检查集成…",
    "Couldn't load integrations.": "无法加载集成。",
    "Checking…": "检查中…",
    "No apps found.": "未找到应用。",
    "Other apps": "其他应用",
    "Opening apps…": "正在打开应用…",
    "Opening Claude…": "正在打开 Claude…",
    "Opening…": "正在打开…",
    "Restarting…": "正在重启…",
    "Starting…": "正在启动…",
    "Resetting…": "正在重置…",
    "Saving…": "正在保存…",

    # ChatGPT 相关
    "Add ChatGPT model": "添加 ChatGPT 模型",
    "Choose ChatGPT models": "选择 ChatGPT 模型",
    "Find ChatGPT model": "查找 ChatGPT 模型",
    "Choose up to ": "最多可选择 ",
    "Click Continue to open ChatGPT. In Codex mode, choose an Ollama model from the model picker for your task.": "点击“继续”打开 ChatGPT。在 Codex 模式下，从模型选择器中为任务选择 Ollama 模型。",
    "Connecting ChatGPT": "正在连接 ChatGPT",
    "Connecting ChatGPT to Ollama…": "正在将 ChatGPT 连接到 Ollama…",
    "Finish installing ChatGPT. Ollama will connect it automatically.": "请完成 ChatGPT 的安装，Ollama 将自动连接它。",
    "Finish installing…": "完成安装中…",
    "Finish connecting ChatGPT": "完成 ChatGPT 连接",
    "Finish disconnecting ChatGPT": "完成 ChatGPT 断开连接",
    "Ollama is downloading the ChatGPT installer…": "Ollama 正在下载 ChatGPT 安装程序…",
    "Ollama models alongside OpenAI models in the ChatGPT Codex model picker": "在 ChatGPT Codex 模型选择器中显示 Ollama 模型（与 OpenAI 模型并列）",
    "Ollama models added alongside Codex models": "Ollama 模型已与 Codex 模型并列显示",
    "Ollama could not add its models to ChatGPT.": "Ollama 无法将其模型添加到 ChatGPT。",
    "Ollama could not install ChatGPT.": "Ollama 无法安装 ChatGPT。",
    "Ollama model mappings for ChatGPT": "ChatGPT 的 Ollama 模型映射",
    "Add Ollama models": "添加 Ollama 模型",
    "Add Ollama models to ChatGPT": "将 Ollama 模型添加到 ChatGPT",
    "Remove Ollama models": "移除 Ollama 模型",
    "Remove Ollama models from ChatGPT": "从 ChatGPT 移除 Ollama 模型",
    "Restart ChatGPT to add Ollama models? Any running task will stop.": "重启 ChatGPT 以添加 Ollama 模型？任何正在运行的任务都将中断。",
    "Restart ChatGPT to update Ollama models? Any running task will stop.": "重启 ChatGPT 以更新 Ollama 模型？任何正在运行的任务都将中断。",
    "Start ChatGPT": "启动 ChatGPT",
    "Restoring ChatGPT’s usual connection…": "正在恢复 ChatGPT 的原有连接…",
    "Retry disconnecting ChatGPT": "重试断开 ChatGPT 连接",
    "Use Ollama models in ChatGPT": "在 ChatGPT 中使用 Ollama 模型",
    "Use Ollama models in Codex mode in ChatGPT.": "在 ChatGPT 的 Codex 模式中使用 Ollama 模型。",
    "Use Ollama models in your Claude Code.": "在你的 Claude Code 中使用 Ollama 模型。",
    "Auto mode needs a cloud model": "自动模式需要云端模型",
    "Upgrade required": "需要升级",

    # 侧栏开关
    "Show sidebar": "显示侧边栏",
    "Hide sidebar": "隐藏侧边栏",
    "Ollama waving": "Ollama 招手图标",

    # 模型详情参数（参数面板）
    "Arguments:": "参数：",
    "Result:": "结果：",

    # 补充剩余拼接片段与错误提示
    " Ollama models to use in ChatGPT.": " 个用于 ChatGPT 的模型。",
    "Auto mode needs a cloud model available to your Ollama.com account.": "自动模式需要一个与您的 Ollama.com 账号关联的云端模型。",
    "Failed to render Mermaid chart": "渲染 Mermaid 图表失败",
    "Install ChatGPT and add Ollama models": "安装 ChatGPT 并添加 Ollama 模型",
    "No description": "暂无描述",
    "Opening link #": "正在打开链接 #",
    "Restart ChatGPT": "重启 ChatGPT",
    "Restart ChatGPT to remove Ollama models? Any running task will stop.": "重启 ChatGPT 以移除 Ollama 模型？任何正在运行的任务都将中断。",
    "Restart Claude Desktop to remove Ollama? Any running task will stop.": "重启 Claude Desktop 以移除 Ollama？任何正在运行的任务都将中断。",
    "Save & restart ChatGPT": "保存并重启 ChatGPT",
    "Save & start ChatGPT": "保存并启动 ChatGPT",
    "Select a cloud model from Ollama.com to use auto mode.": "从 Ollama.com 选择一个云端模型以使用自动模式。",
    "We’ll download ChatGPT and connect it to Ollama.": "我们将下载 ChatGPT 并将其连接到 Ollama。",
    "We’ll download Claude and connect it to Ollama.": "我们将下载 Claude 并将其连接到 Ollama。",
    "The request was interrupted.": "请求已被中断。",
    "Ollama connected Claude, but could not open the app.": "Ollama 已连接 Claude，但无法打开应用。",
    "Ollama could not apply the ChatGPT models.": "Ollama 无法应用 ChatGPT 模型。",
    "Ollama could not apply the Claude model mappings.": "Ollama 无法应用 Claude 模型映射。",
    "Ollama could not disconnect from Claude.": "Ollama 无法断开与 Claude 的连接。",
    "Ollama could not finish connecting ChatGPT.": "Ollama 未能完成与 ChatGPT 的连接。",
    "Ollama could not finish connecting Claude.": "Ollama 未能完成与 Claude 的连接。",
    "Ollama could not load the ChatGPT model settings.": "Ollama 无法加载 ChatGPT 模型设置。",
    "Ollama could not load your models.": "Ollama 无法加载你的模型。",
    "Ollama could not open the Claude installer.": "Ollama 无法打开 Claude 安装程序。",
    "Ollama could not read the ChatGPT connection status.": "Ollama 无法读取 ChatGPT 的连接状态。",
    "Ollama could not read the Claude connection status.": "Ollama 无法读取 Claude 的连接状态。",
    "Ollama could not remove its models from ChatGPT.": "Ollama 无法从 ChatGPT 移除其模型。",
    "Ollama could not reset every setting. Check the settings above and try again.": "Ollama 无法重置所有设置，请检查上方设置项后重试。",
    "Ollama could not reset the ChatGPT models.": "Ollama 无法重置 ChatGPT 模型。",
    "Ollama could not reset the Claude model mappings.": "Ollama 无法重置 Claude 模型映射。",
    "Ollama could not update Claude auto mode.": "Ollama 无法更新 Claude 自动模式。",
    "Ollama models removed · Codex models remain available": "Ollama 模型已移除 · Codex 模型仍可用",
    "Unable to save setup. Please try again.": "无法保存设置，请重试。",
    "Unable to start sign in. Please try again.": "无法发起登录，请重试。",
    "Failed to disconnect Ollama account": "断开 Ollama 账号连接失败",
    "Failed to delete chat": "删除对话失败",
    "Failed to delete chat:": "删除对话失败：",
    "Failed to copy chat data:": "复制对话数据失败：",
    "Failed to rename chat:": "重命名对话失败：",
    "Failed to reset settings:": "重置设置失败：",
    "Failed to save onboarding state:": "保存初始设置状态失败：",
    "Failed to start sign in:": "发起登录失败：",
    "Failed to update model:": "更新模型失败：",
    "Failed to fetch cloud models:": "获取云端模型列表失败：",
    "Failed to get text from error response": "无法读取错误响应内容",
}

# 仅在 UI 上下文（children/title/label/placeholder/description/tooltip/aria-label/idleLabel 及其三元表达式、children 数组）替换的短词
UI_ONLY = {
    "Settings": "设置",
    "Settings...": "设置...",
    "Launch": "启动",
    "Rename": "重命名",
    "Delete": "删除",
    "Copy": "复制",
    "Copied": "已复制",
    "Save": "保存",
    "Saved": "已保存",
    "Cancel": "取消",
    "Confirm": "确认",
    "Close": "关闭",
    "Open": "打开",
    "Continue": "继续",
    "Back": "返回",
    "Next": "下一步",
    "Done": "完成",
    "Search": "搜索",
    "Clear": "清除",
    "Reset": "重置",
    "Edit": "编辑",
    "Remove": "移除",
    "Add": "添加",
    "Update": "更新",
    "Upgrade": "升级",
    "Error": "错误",
    "Retry": "重试",
    "Manage": "管理",
    "Apps": "应用",
    "Chat": "对话",
    "Cloud": "云端",
    "Low": "低",
    "Medium": "中",
    "High": "高",
    "Recommended": "推荐",
    "Browse": "浏览",
    "Connect": "连接",
    "Connecting…": "正在连接…",
    "Disconnecting…": "正在断开…",
    "Markdown": "Markdown",
    "CSV": "CSV",
    "Quote": "引用",
    "Select a model": "选择一个模型",
    "Select model": "选择模型",
    "Select models": "选择模型",
    "Other apps": "其他应用",
    "Claude settings": "Claude 设置",
    "Choose up to ": "最多可选择 ",
    "Web fetch results": "网页抓取结果",
    "Web search results": "联网搜索结果",
    "Raw tool result": "工具原始结果",
    "Models": "模型",
    "Upload": "上传",
    "Download": "下载",
    "Enabled": "已启用",
    "Disabled": "已禁用",
    "Offline": "离线",
    "Online": "在线",
}

# 带变量的模板字符串静态片段映射（精确匹配 template_part）
TEMPLATE_PARTS = {
    " command copied": " 命令已复制",
    "Copy ": "复制 ",
    " command": " 命令",
    " plan required": " 套餐专属",
    " to use auto mode.": " 以使用自动模式。",
    "Select one of ": "请选择 ",
    "Ollama model for ": "Ollama 模型（用于 ",
    "Find model for ": "查找模型（用于 ",
    "Couldn’t copy the ": "无法复制 ",
}

# 正则模板替换：直接匹配完整反引号模板串原文，\1 \2 引用保留原变量表达式
TEMPLATE_REGEX = [
    [r"`Thought for (\$\{[^`]+\}) seconds`", r"`思考了 \1 秒`"],
    [r"`Connected to Ollama · (\$\{\w+\}) \$\{[^`]+\} this session`", r"`已连接至 Ollama · 本次会话已请求 \1 次`"],
    [r"`(\$\{\w+\}) \$\{[^`]+\} this session`", r"`本次会话已请求 \1 次`"],
    [r"`Claude is taking too long to \$\{[^`]+\}\. Try again\.`", r"`Claude 操作超时，请检查后重试。`"],
    [r"`Select one of (\$\{[^`]+\}) to use auto mode\.`", r"`请选择 \1 中的一个模型以使用自动模式`"],
]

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
    # children 数组内：children:[...,
    if re.search(r'\bchildren\s*:\s*\[[^\]]*$', prev_stripped):
        return True
    # 三元分支：prev 末尾是 ? 或 :，且往前找 100 字符内存在 UI 属性开头（排除 ? 是三目运算符中的数字/变量直接比较）
    if prev_stripped.endswith("?") or prev_stripped.endswith(":"):
        # 排除对象属性的 key 分隔符（比如 { title: a ? "x" : "y" } 中第一个 : 前面是标识符）
        head = prev_stripped[:-1].rstrip()
        if prev_stripped.endswith(":") and re.search(r'[\w$"\']$', head):
            # 这通常是对象属性的冒号，或者三元中的分支冒号！区分：看 head 后面是否已有冒号且前面有 UI key
            pass
        # 向前看 120 字符是否有 UI 属性定义
        window = prev[-130:]
        if re.search(r'(?:\b(?:children|title|label|placeholder|description|tooltip|alt|idleLabel)|["\']aria-label["\'])\s*:', window):
            return True
        if '?' in prev_stripped[-60:] and not re.search(r'===?|\!==?|\?\?', prev_stripped[-6:]):
            # 简短三元链中的分支
            return True
    return False


def build():
    # 合并 ref 中命中当前 bundle 的词条到 exact（排除已在 ui_only 的）
    base_dir = BASE if (BASE / "main_bundle.js").is_file() else BASE.parent
    ref_path = base_dir / "ref_dict.json"
    exact = dict(EXACT)
    ui_only = dict(UI_ONLY)
    tp = dict(TEMPLATE_PARTS)

    bundle_path = base_dir / "main_bundle.js"
    code = bundle_path.read_text(encoding="utf-8")

    if ref_path.exists():
        ref = json.loads(ref_path.read_text(encoding="utf-8"))
        for k, v in ref.items():
            if k in exact or k in ui_only:
                continue
            # 统一中文标点（去掉半角逗号/冒号风格问题，做简单清理）
            v_clean = v.replace(",", "，") if "，" not in v else v
            # 检查是否包含中文标点混用
            exact[k] = v

    # 安全审查：把 exact 中出现在危险属性位置的词条移到 ui_only
    tokens = scan_js_strings(code)
    exact_keys = set(exact.keys())
    dangerous_counts = {}
    for t in tokens:
        if t["kind"] != "string":
            continue
        val = t["value"]
        if val in exact_keys:
            prev = t["prev"].rstrip()
            # name 字段如果是 Today 等纯分组标题可放行；这里仅检查强逻辑属性
            if DANGER_PROP_RE.search(prev):
                dangerous_counts.setdefault(val, []).append(prev[-50:])

    for k in dangerous_counts:
        ui_only[k] = exact.pop(k)

    # 再把 ui_only 中的词条用更严格上下文过滤验证一次
    ov_path = Path(__file__).resolve().parent / "extra_overrides.json"
    if ov_path.is_file():
        ov = json.loads(ov_path.read_text(encoding="utf-8"))
        exact.update(ov.get("exact", {}))
        ui_only.update(ov.get("ui_only", {}))
        tp.update(ov.get("template_parts", {}))
        t_regex = ov.get("template_regex", TEMPLATE_REGEX)
    else:
        t_regex = TEMPLATE_REGEX

    out = {
        "_comment": "Ollama 桌面端汉化词典。exact=完整字面量匹配；ui_only=仅界面属性上下文匹配（防止误改内部枚举）；template_parts=模板片段匹配。可自行增删修改。",
        "exact": exact,
        "ui_only": ui_only,
        "template_parts": tp,
        "template_regex": t_regex,
    }
    out_path = BASE / "zh-CN.json"
    out_path.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"exact: {len(exact)}, ui_only: {len(ui_only)}, template_parts: {len(tp)}")
    print(f"Moved {len(dangerous_counts)} keys to ui_only due to non-UI property context:")
    for k, samples in dangerous_counts.items():
        print(f"  {k!r} -> {samples[0]}")

    # 统计覆盖率
    matched = 0
    for t in tokens:
        if t["kind"] == "string":
            v = t["value"]
            if v in exact or (v in ui_only and is_ui_context(t["prev"])):
                matched += 1
    print(f"Total string tokens matched: {matched}")


if __name__ == "__main__":
    build()
