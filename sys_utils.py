"""Windows 系统集成辅助：路径查找、进程管理、注册表自启动、快捷方式、配置存储"""
import ctypes
import json
import os
import re
import subprocess
import time
import winreg
from ctypes import wintypes
from pathlib import Path

APP_NAME = "OllamaZh"
REG_RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
REG_VALUE_NAME = "Ollama"

CREATE_NO_WINDOW = 0x08000000
TH32CS_SNAPPROCESS = 0x00000002


class PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [
        ("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD), ("th32ProcessID", wintypes.DWORD),
        ("th32DefaultHeapID", ctypes.POINTER(ctypes.c_ulong)), ("th32ModuleID", wintypes.DWORD),
        ("cntThreads", wintypes.DWORD), ("th32ParentProcessID", wintypes.DWORD),
        ("pcPriClassBase", wintypes.LONG), ("dwFlags", wintypes.DWORD),
        ("szExeFile", ctypes.c_wchar * 260),
    ]


def config_dir():
    p = Path(os.environ.get("APPDATA", str(Path.home()))) / APP_NAME
    p.mkdir(parents=True, exist_ok=True)
    return p


def load_config():
    cfg_file = config_dir() / "config.json"
    if cfg_file.exists():
        try:
            return json.loads(cfg_file.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {}


def save_config(cfg):
    (config_dir() / "config.json").write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")


def _valid_ollama_dir(d):
    if not d:
        return None
    p = Path(d)
    if p.is_file() and p.name.lower() in ("ollama app.exe", "ollama.exe"):
        p = p.parent
    if (p / "ollama app.exe").is_file():
        return p
    return None


def find_ollama_dir(manual_path=None):
    # 1. 手动指定优先
    if manual_path:
        p = _valid_ollama_dir(manual_path)
        if p:
            return p

    # 2. 配置文件保存路径
    cfg = load_config()
    p = _valid_ollama_dir(cfg.get("ollama_dir"))
    if p:
        return p

    # 3. 注册表卸载项
    uninstall_roots = [
        (winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Uninstall"),
        (winreg.HKEY_LOCAL_MACHINE, r"Software\Microsoft\Windows\CurrentVersion\Uninstall"),
        (winreg.HKEY_LOCAL_MACHINE, r"Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"),
    ]
    for root, sub in uninstall_roots:
        try:
            with winreg.OpenKey(root, sub) as key:
                count = winreg.QueryInfoKey(key)[0]
                for i in range(count):
                    try:
                        name = winreg.EnumKey(key, i)
                        with winreg.OpenKey(key, name) as subkey:
                            vals = {}
                            for v_i in range(winreg.QueryInfoKey(subkey)[1]):
                                k, v, _ = winreg.EnumValue(subkey, v_i)
                                if k in ("DisplayIcon", "InstallLocation", "DisplayName"):
                                    vals[k] = str(v)
                            if "ollama" in vals.get("DisplayName", "").lower():
                                for field in ("InstallLocation", "DisplayIcon"):
                                    res = _valid_ollama_dir(vals.get(field, "").strip('"'))
                                    if res:
                                        return res
                    except OSError:
                        continue
        except OSError:
            continue

    # 4. 注册表 Run 启动项里的路径
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, REG_RUN_KEY) as key:
            val, _ = winreg.QueryValueEx(key, REG_VALUE_NAME)
            # 提取双引号内路径或 exe 路径
            m = re.search(r'"([^"]+\.exe)"', val) or re.search(r'([A-Za-z]:\\[^"]+?\.exe)', val)
            if m:
                res = _valid_ollama_dir(m.group(1))
                if res:
                    return res
    except OSError:
        pass

    # 5. PATH 中的 ollama.exe
    for p_dir in os.environ.get("PATH", "").split(os.pathsep):
        res = _valid_ollama_dir(os.path.join(p_dir, "ollama.exe"))
        if res:
            return res

    # 6. 常见安装目录兜底
    local_app = os.environ.get("LOCALAPPDATA", "")
    for cand in [
        os.path.join(local_app, "Programs", "Ollama"),
        r"C:\Program Files\Ollama",
        r"E:\Ollama",
        r"D:\Ollama",
        r"C:\Ollama",
    ]:
        res = _valid_ollama_dir(cand)
        if res:
            return res
    return None


def enum_process_pids(exe_name):
    """返回指定可执行文件名的所有进程 PID 列表"""
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
    kernel32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    kernel32.Process32FirstW.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
    kernel32.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]

    snap = kernel32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    pids = []
    if snap and snap != ctypes.c_void_p(-1).value:
        try:
            pe = PROCESSENTRY32W()
            pe.dwSize = ctypes.sizeof(PROCESSENTRY32W)
            ok = kernel32.Process32FirstW(snap, ctypes.byref(pe))
            while ok:
                if pe.szExeFile.lower() == exe_name.lower():
                    pids.append(pe.th32ProcessID)
                ok = kernel32.Process32NextW(snap, ctypes.byref(pe))
        finally:
            kernel32.CloseHandle(snap)
    return pids


def is_app_running():
    return len(enum_process_pids("ollama app.exe")) > 0


def stop_ollama_processes(include_server=True, timeout_sec=8):
    """关闭正在运行的 Ollama 进程（先温和关闭窗口，再强制结束剩余进程）"""
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    app_pids = enum_process_pids("ollama app.exe")
    server_pids = enum_process_pids("ollama.exe") if include_server else []

    # 先尝试向顶层窗口发送 WM_CLOSE（温和退出）
    EnumWindowsProc = ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)
    targets = set(app_pids)
    def cb(hwnd, lparam):
        pid = wintypes.DWORD(0)
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value in targets:
            user32.PostMessageW(hwnd, 0x0010, 0, 0)  # WM_CLOSE
        return True
    user32.EnumWindows(EnumWindowsProc(cb), 0)

    deadline = time.time() + 3
    while time.time() < deadline:
        alive = [p for p in enum_process_pids("ollama app.exe") if p in targets]
        if not alive:
            break
        time.sleep(0.3)

    # 强制结束剩余
    for pid in list(enum_process_pids("ollama app.exe")) + list(enum_process_pids("ollama.exe") if include_server else []):
        h = kernel32.OpenProcess(0x0001, False, pid)  # PROCESS_TERMINATE
        if h:
            kernel32.TerminateProcess(h, 0)
            kernel32.CloseHandle(h)

    # 等待退出完成
    end_t = time.time() + timeout_sec
    while time.time() < end_t:
        running = enum_process_pids("ollama app.exe")
        if include_server:
            running += enum_process_pids("ollama.exe")
        if not running:
            return True
        time.sleep(0.3)
    return False


def get_ollama_version(ollama_dir):
    ollama_exe = Path(ollama_dir) / "ollama.exe"
    if not ollama_exe.exists():
        return "未知"
    try:
        r = subprocess.run([str(ollama_exe), "--version"], capture_output=True, text=True, timeout=5, creationflags=CREATE_NO_WINDOW)
        out = (r.stdout or r.stderr or "").strip()
        m = re.search(r'(\d+\.\d+\.\d+)', out)
        return m.group(1) if m else out or "未知"
    except Exception:
        return "未知"


def get_launch_entry():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, REG_RUN_KEY) as key:
            val, _ = winreg.QueryValueEx(key, REG_VALUE_NAME)
            return val
    except OSError:
        return None


def _main_script_path():
    return Path(__file__).resolve().parent / "app_main.py"


def is_autostart_zh():
    """判断当前注册表 Ollama 自启项是否指向本工具托管"""
    val = get_launch_entry()
    if not val:
        return False
    return _main_script_path().name in val and "--launch" in val


def _preferred_python_exe(prefer_w=True):
    """优先返回同目录的 pythonw.exe（无黑窗口），不存在时回退 python.exe"""
    import sys
    exe = Path(sys.executable)
    if prefer_w:
        w = exe.with_name("pythonw.exe")
        if w.is_file():
            return str(w)
    return str(exe)


def set_autostart_zh(ollama_dir, enable=True):
    """开启/关闭开机中文自启（备份并还原官方启动项）"""
    key = winreg.CreateKey(winreg.HKEY_CURRENT_USER, REG_RUN_KEY)
    with key:
        cfg = load_config()
        current = None
        try:
            current, _ = winreg.QueryValueEx(key, REG_VALUE_NAME)
        except OSError:
            pass

        if enable:
            if current and not is_autostart_zh():
                cfg["official_autostart_cmd"] = current
            if ollama_dir and _valid_ollama_dir(ollama_dir):
                cfg["ollama_dir"] = str(Path(ollama_dir))
            save_config(cfg)
            cmd = f'"{_preferred_python_exe(True)}" "{_main_script_path()}" --launch'
            winreg.SetValueEx(key, REG_VALUE_NAME, 0, winreg.REG_SZ, cmd)
        else:
            official_cmd = cfg.get("official_autostart_cmd") or f'"{Path(ollama_dir) / "ollama app.exe"}"'
            winreg.SetValueEx(key, REG_VALUE_NAME, 0, winreg.REG_SZ, official_cmd)
            cfg["official_autostart_cmd"] = None
            save_config(cfg)


class _GUID(ctypes.Structure):
    _fields_ = [("Data1", ctypes.c_uint32), ("Data2", ctypes.c_uint16), ("Data3", ctypes.c_uint16), ("Data4", ctypes.c_ubyte * 8)]

    def __init__(self, d1, d2, d3, d4bytes):
        super().__init__()
        self.Data1 = d1
        self.Data2 = d2
        self.Data3 = d3
        self.Data4 = (ctypes.c_ubyte * 8)(*d4bytes)


def _com_call_w(obj_ptr, index, argtypes, *values):
    vtable_ptr = ctypes.cast(ctypes.c_void_p.from_address(obj_ptr).value, ctypes.POINTER(ctypes.c_void_p))
    fn_addr = vtable_ptr[index]
    FUNC = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, *argtypes)
    return FUNC(fn_addr)(obj_ptr, *values)


def write_lnk_com(lnk_path, target, args, workdir, icon):
    """纯 Python ctypes 调用 Windows IShellLinkW COM 接口生成标准快捷方式"""
    ole32 = ctypes.windll.ole32
    ole32.CoInitialize(None)
    try:
        clsid = _GUID(0x00021401, 0x0000, 0x0000, (0xC0, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x46))
        iid_ishelllink = _GUID(0x000214F9, 0x0000, 0x0000, (0xC0, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x46))
        iid_ipersist = _GUID(0x0000010B, 0x0000, 0x0000, (0xC0, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x46))

        p_sl = ctypes.c_void_p(0)
        ole32.CoCreateInstance(ctypes.byref(clsid), None, 1, ctypes.byref(iid_ishelllink), ctypes.byref(p_sl))
        if not p_sl:
            raise RuntimeError("CoCreateInstance ShellLink 失败")
        try:
            # IShellLinkW vtable 索引: SetWorkingDirectory(9), SetArguments(11), SetDescription(7), SetIconLocation(17), SetPath(20)
            t_str = os.path.normpath(str(target))
            w_str = os.path.normpath(str(workdir))
            i_str = os.path.normpath(str(icon)) if icon else ""
            a_str = str(args)
            for hr, label in [
                (_com_call_w(p_sl.value, 20, [ctypes.c_wchar_p], t_str), "SetPath"),
                (_com_call_w(p_sl.value, 11, [ctypes.c_wchar_p], a_str), "SetArguments"),
                (_com_call_w(p_sl.value, 9, [ctypes.c_wchar_p], w_str), "SetWorkingDirectory"),
                (_com_call_w(p_sl.value, 7, [ctypes.c_wchar_p], "以中文界面启动 Ollama（内存补丁，不修改原文件）"), "SetDescription"),
                (_com_call_w(p_sl.value, 17, [ctypes.c_wchar_p, ctypes.c_int], i_str, 0), "SetIconLocation"),
            ]:
                if hr != 0:
                    raise RuntimeError(f"{label} 失败: HRESULT={hex(hr & 0xFFFFFFFF)}")

            # QueryInterface 获取 IPersistFile (vtable 索引 0)
            p_pf = ctypes.c_void_p(0)
            hr = _com_call_w(p_sl.value, 0, [ctypes.POINTER(_GUID), ctypes.POINTER(ctypes.c_void_p)], ctypes.byref(iid_ipersist), ctypes.byref(p_pf))
            if hr != 0 or not p_pf:
                raise RuntimeError(f"QueryInterface IPersistFile 失败: {hr}")
            try:
                # IPersistFile.Save (vtable 索引 6, 参数 LPCOLESTR pszFileName, BOOL fRemember)
                hr = _com_call_w(p_pf.value, 6, [ctypes.c_wchar_p, wintypes.BOOL], str(lnk_path), True)
                if hr != 0:
                    raise RuntimeError(f"IPersistFile.Save 失败: HRESULT={hex(hr & 0xFFFFFFFF)}")
            finally:
                _com_release(p_pf.value)
        finally:
            _com_release(p_sl.value)
    finally:
        ole32.CoUninitialize()


def _com_release(obj_ptr):
    vtable_ptr = ctypes.cast(ctypes.c_void_p.from_address(obj_ptr).value, ctypes.POINTER(ctypes.c_void_p))
    FUNC = ctypes.WINFUNCTYPE(ctypes.c_ulong, ctypes.c_void_p)
    FUNC(vtable_ptr[2])(obj_ptr)


def create_desktop_shortcut(app_dir):
    """创建桌面“Ollama（中文）”快捷方式（指向 python.exe 运行 app_main.py --launch）"""
    import sys
    desktop = Path(os.environ.get("USERPROFILE", str(Path.home()))) / "Desktop"
    onedrive_desktop = Path(os.environ.get("USERPROFILE", "")) / "OneDrive" / "Desktop"
    if onedrive_desktop.exists() and not desktop.exists():
        desktop = onedrive_desktop
    lnk = desktop / "Ollama（中文）.lnk"
    write_lnk_com(
        str(lnk),
        _preferred_python_exe(True),
        f'"{_main_script_path()}" --launch',
        str(app_dir),
        str(Path(app_dir) / "ollama app.exe"),
    )
    if not lnk.exists():
        raise RuntimeError("创建快捷方式失败")
    return lnk
