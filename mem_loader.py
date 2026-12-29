"""
内存补丁启动器：不修改磁盘上的 ollama app.exe，在进程启动前把汉化字节写入其内存映像。
完美绕过 Smart App Control 对修改后磁盘文件的签名拦截，原版签名始终有效。
"""
import ctypes
import struct
import subprocess
import time
from ctypes import wintypes
from pathlib import Path

from patcher import patch_exe_bytes, _parse_pe_sections

kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

# 常量
CREATE_SUSPENDED = 0x00000004
CREATE_UNICODE_ENVIRONMENT = 0x00000400
MEM_COMMIT = 0x1000
PAGE_READONLY = 0x02
PAGE_READWRITE = 0x04
PAGE_EXECUTE_READ = 0x20
PAGE_EXECUTE_READWRITE = 0x40
PAGE_WRITECOPY = 0x08
PAGE_EXECUTE_WRITECOPY = 0x80
TH32CS_SNAPMODULE = 0x00000008
TH32CS_SNAPMODULE32 = 0x00000010
PROCESS_ALL_ACCESS = 0x1F0FFF
PROCESS_VM_OPERATION = 0x0008
PROCESS_VM_WRITE = 0x0020
PROCESS_VM_READ = 0x0010
PROCESS_QUERY_INFORMATION = 0x0400


class STARTUPINFOW(ctypes.Structure):
    _fields_ = [
        ("cb", wintypes.DWORD),
        ("lpReserved", wintypes.LPWSTR),
        ("lpDesktop", wintypes.LPWSTR),
        ("lpTitle", wintypes.LPWSTR),
        ("dwX", wintypes.DWORD),
        ("dwY", wintypes.DWORD),
        ("dwXSize", wintypes.DWORD),
        ("dwYSize", wintypes.DWORD),
        ("dwXCountChars", wintypes.DWORD),
        ("dwYCountChars", wintypes.DWORD),
        ("dwFillAttribute", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("wShowWindow", wintypes.WORD),
        ("cbReserved2", wintypes.WORD),
        ("lpReserved2", ctypes.POINTER(ctypes.c_byte)),
        ("hStdInput", wintypes.HANDLE),
        ("hStdOutput", wintypes.HANDLE),
        ("hStdError", wintypes.HANDLE),
    ]


class STARTUPINFOEXW(ctypes.Structure):
    _fields_ = [("StartupInfo", STARTUPINFOW), ("lpAttributeList", ctypes.c_void_p)]


class PROCESS_INFORMATION(ctypes.Structure):
    _fields_ = [
        ("hProcess", wintypes.HANDLE),
        ("hThread", wintypes.HANDLE),
        ("dwProcessId", wintypes.DWORD),
        ("dwThreadId", wintypes.DWORD),
    ]


class MODULEENTRY32W(ctypes.Structure):
    _fields_ = [
        ("dwSize", wintypes.DWORD),
        ("th32ModuleID", wintypes.DWORD),
        ("th32ProcessID", wintypes.DWORD),
        ("GlblcntUsage", wintypes.DWORD),
        ("ProccntUsage", wintypes.DWORD),
        ("modBaseAddr", ctypes.POINTER(ctypes.c_byte)),
        ("modBaseSize", wintypes.DWORD),
        ("hModule", wintypes.HMODULE),
        ("szModule", ctypes.c_wchar * 256),
        ("szExePath", ctypes.c_wchar * 260),
    ]


kernel32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
kernel32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
kernel32.Module32FirstW.argtypes = [wintypes.HANDLE, ctypes.POINTER(MODULEENTRY32W)]
kernel32.Module32FirstW.restype = wintypes.BOOL
kernel32.Module32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(MODULEENTRY32W)]
kernel32.Module32NextW.restype = wintypes.BOOL
kernel32.VirtualProtectEx.argtypes = [wintypes.HANDLE, ctypes.c_void_p, ctypes.c_size_t, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD)]
kernel32.VirtualProtectEx.restype = wintypes.BOOL
kernel32.WriteProcessMemory.argtypes = [wintypes.HANDLE, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t, ctypes.POINTER(ctypes.c_size_t)]
kernel32.WriteProcessMemory.restype = wintypes.BOOL
kernel32.ReadProcessMemory.argtypes = [wintypes.HANDLE, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t, ctypes.POINTER(ctypes.c_size_t)]
kernel32.ReadProcessMemory.restype = wintypes.BOOL
kernel32.ResumeThread.argtypes = [wintypes.HANDLE]
kernel32.ResumeThread.restype = wintypes.DWORD
kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
kernel32.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
kernel32.CreateFileW.restype = wintypes.HANDLE
kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
kernel32.OpenProcess.restype = wintypes.HANDLE
kernel32.SetHandleInformation.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.DWORD]
kernel32.SetHandleInformation.restype = wintypes.BOOL
kernel32.InitializeProcThreadAttributeList.argtypes = [ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD, ctypes.POINTER(ctypes.c_size_t)]
kernel32.InitializeProcThreadAttributeList.restype = wintypes.BOOL
kernel32.UpdateProcThreadAttribute.argtypes = [ctypes.c_void_p, wintypes.DWORD, ctypes.c_size_t, ctypes.c_void_p, ctypes.c_size_t, ctypes.c_void_p, ctypes.c_void_p]
kernel32.UpdateProcThreadAttribute.restype = wintypes.BOOL
kernel32.DeleteProcThreadAttributeList.argtypes = [ctypes.c_void_p]


def get_image_base_via_peb(h_process):
    """通过 NtQueryInformationProcess 获取 PEB，再读 PEB+0x10 的 ImageBaseAddress（支持挂起状态，兼容新旧布局）"""
    ntdll = ctypes.WinDLL("ntdll")
    ntdll.NtQueryInformationProcess.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.c_void_p, wintypes.ULONG, ctypes.POINTER(wintypes.ULONG)]
    buf = (ctypes.c_byte * 64)()
    ret_len = wintypes.ULONG(0)
    status = ntdll.NtQueryInformationProcess(h_process, 0, buf, 64, ctypes.byref(ret_len))
    if status != 0:
        raise OSError(f"NtQueryInformationProcess 失败: NTSTATUS={hex(status & 0xFFFFFFFF)}")
    raw = ctypes.string_at(buf, 64)

    for offset in (16, 8):  # Win11 24H2+ 带 Size 头为 16，经典布局为 8
        peb_addr = struct.unpack_from("<Q", raw, offset)[0]
        if peb_addr < 0x10000:
            continue
        img_base_buf = (ctypes.c_byte * 8)()
        read_n = ctypes.c_size_t(0)
        ok = kernel32.ReadProcessMemory(h_process, ctypes.c_void_p(peb_addr + 0x10), img_base_buf, 8, ctypes.byref(read_n))
        if not ok or read_n.value != 8:
            continue
        img_base = struct.unpack_from("<Q", ctypes.string_at(img_base_buf, 8))[0]
        # 验证 MZ 魔数
        mz_buf = (ctypes.c_byte * 2)()
        ok2 = kernel32.ReadProcessMemory(h_process, ctypes.c_void_p(img_base), mz_buf, 2, ctypes.byref(read_n))
        if ok2 and ctypes.string_at(mz_buf, 2) == b"MZ":
            return img_base

    raise OSError(f"未能定位进程主模块 ImageBase: err={ctypes.get_last_error()}")


def _diff_ranges(orig: bytes, patched: bytes, gap=64):
    """计算两个等长字节串的差异区间（合并相邻小间隔）"""
    if len(orig) != len(patched):
        raise ValueError("长度不一致")
    ranges = []
    start = None
    last_diff = None
    # 以 4KB 块加速扫描，避免逐字节 Python 循环太慢
    step = 4096
    for pos in range(0, len(orig), step):
        chunk_o = orig[pos:pos + step]
        chunk_p = patched[pos:pos + step]
        if chunk_o == chunk_p:
            continue
        # 找到块内精确起止
        i = 0
        n = len(chunk_o)
        while i < n and chunk_o[i] == chunk_p[i]:
            i += 1
        j = n - 1
        while j >= i and chunk_o[j] == chunk_p[j]:
            j -= 1
        s, e = pos + i, pos + j + 1
        if start is None:
            start, last_diff = s, e
        elif s - last_diff <= gap:
            last_diff = e
        else:
            ranges.append((start, last_diff))
            start, last_diff = s, e
    if start is not None:
        ranges.append((start, last_diff))
    return ranges


def _file_off_to_rva(off, image_base, sections):
    # sections: [(va, rsize, rptr), ...]
    for va, rsize, rptr in sections:
        if rptr <= off < rptr + rsize:
            return va + (off - rptr)
    raise ValueError(f"文件偏移 {off} 不在任何节内")


def apply_memory_patch_to_process(h_process, pid, orig: bytes, patched: bytes):
    image_base, sections = _parse_pe_sections(orig)
    base_addr = get_image_base_via_peb(h_process)
    ranges = _diff_ranges(orig, patched)

    written = 0
    for s_off, e_off in ranges:
        # 把整段映射到内存 RVA（注意区间可能跨节，但我们的修改都集中在主 bundle / html / text 小段内）
        try:
            rva = _file_off_to_rva(s_off, image_base, sections)
        except ValueError:
            continue
        addr = base_addr + rva
        data_chunk = patched[s_off:e_off]
        size = len(data_chunk)

        old_prot = wintypes.DWORD(0)
        if not kernel32.VirtualProtectEx(h_process, addr, size, PAGE_EXECUTE_READWRITE, ctypes.byref(old_prot)):
            raise OSError(f"VirtualProtectEx 失败 (addr={hex(addr)}): {ctypes.get_last_error()}")
        written_n = ctypes.c_size_t(0)
        ok = kernel32.WriteProcessMemory(h_process, addr, data_chunk, size, ctypes.byref(written_n))
        # 恢复原保护属性
        restore = wintypes.DWORD(0)
        kernel32.VirtualProtectEx(h_process, addr, size, old_prot.value, ctypes.byref(restore))
        if not ok or written_n.value != size:
            raise OSError(f"WriteProcessMemory 失败: {ctypes.get_last_error()}")
        written += written_n.value
    return len(ranges), written


def ensure_user_dict():
    """返回外置词典路径：优先使用工具同目录的 zh-CN.json，方便用户直接编辑"""
    import shutil
    from sys_utils import config_dir
    dst = config_dir() / "zh-CN.json"
    same_dir_dict = Path(__file__).resolve().parent / "zh-CN.json"
    if same_dir_dict.is_file():
        return str(same_dir_dict)
    if dst.exists():
        return str(dst)
    candidates = []
    if hasattr(sys, "_MEIPASS"):
        candidates.append(Path(sys._MEIPASS) / "zh-CN.json")
    candidates.append(Path(sys.executable).resolve().parent / "zh-CN.json")
    candidates.append(Path(__file__).resolve().parent / "zh-CN.json")
    for src in candidates:
        if src.is_file():
            try:
                shutil.copyfile(str(src), str(dst))
                return str(dst)
            except OSError:
                return str(src)
    return str(candidates[-1])


def launch_patched_ollama(exe_path, dict_path=None, progress_cb=None, extra_env=None, stop_existing=True):
    exe_path = str(Path(exe_path).resolve())
    work_dir = str(Path(exe_path).parent)
    if dict_path is None:
        dict_path = ensure_user_dict()

    if stop_existing:
        from sys_utils import stop_ollama_processes, is_app_running
        # 先关闭旧的桌面壳（保留已运行的后端服务以便复用，若单实例冲突再处理）
        stop_ollama_processes(include_server=False)
        # 清理 pid 锁文件避免残留锁导致新实例误判
        try:
            import os
            pid_file = Path(os.environ.get("LOCALAPPDATA", "")) / "Ollama" / "ollama.pid"
            # ollama.pid 属于后端服务，不要删后端的；前端锁是窗口 OllamaClass 已由关闭保证释放
            time.sleep(1)
        except Exception:
            pass
    orig = Path(exe_path).read_bytes()
    patched, stats = patch_exe_bytes(orig, dict_path=dict_path, progress_cb=progress_cb)
    if len(orig) != len(patched):
        raise RuntimeError("补丁字节长度与原始文件不一致")

    # 将子进程标准句柄重定向到 NUL，并用句柄白名单（STARTUPINFOEX）限制只继承这 2 个句柄。
    # 这样既能避免父进程退出时 Ollama 被控制台连带关闭，也不会把外部 capture_output 管道带进 Ollama 导致调用方阻塞。
    h_nul_r = kernel32.CreateFileW("NUL", 0x80000000, 3, None, 3, 0x80, None)
    h_nul_w = kernel32.CreateFileW("NUL", 0x40000000, 3, None, 3, 0x80, None)
    if h_nul_r and h_nul_r != -1:
        kernel32.SetHandleInformation(h_nul_r, 0x1, 0x1)
    if h_nul_w and h_nul_w != -1:
        kernel32.SetHandleInformation(h_nul_w, 0x1, 0x1)

    siex = STARTUPINFOEXW()
    siex.StartupInfo.cb = ctypes.sizeof(STARTUPINFOEXW)
    siex.StartupInfo.dwFlags = 0x100  # STARTF_USESTDHANDLES
    siex.StartupInfo.hStdInput = h_nul_r
    siex.StartupInfo.hStdOutput = h_nul_w
    siex.StartupInfo.hStdError = h_nul_w

    attr_size = ctypes.c_size_t(0)
    kernel32.InitializeProcThreadAttributeList(None, 1, 0, ctypes.byref(attr_size))
    attr_buf = (ctypes.c_byte * attr_size.value)()
    siex.lpAttributeList = ctypes.cast(attr_buf, ctypes.c_void_p).value
    handle_array = (wintypes.HANDLE * 2)(h_nul_r, h_nul_w)
    attr_initialized = False
    if kernel32.InitializeProcThreadAttributeList(siex.lpAttributeList, 1, 0, ctypes.byref(attr_size)):
        attr_initialized = True
        if not kernel32.UpdateProcThreadAttribute(siex.lpAttributeList, 0, 0x00020002, handle_array, ctypes.sizeof(handle_array), None, None):
            kernel32.DeleteProcThreadAttributeList(siex.lpAttributeList)
            attr_initialized = False

    pi = PROCESS_INFORMATION()
    cmdline = ctypes.create_unicode_buffer(f'"{exe_path}"')
    env_ptr = None
    flags = CREATE_SUSPENDED | (0x00080000 if attr_initialized else 0)  # EXTENDED_STARTUPINFO_PRESENT
    if extra_env:
        import os
        env_dict = dict(os.environ)
        env_dict.update(extra_env)
        env_str = "\x00".join(f"{k}={v}" for k, v in env_dict.items()) + "\x00\x00"
        env_ptr = ctypes.create_unicode_buffer(env_str)
        flags |= CREATE_UNICODE_ENVIRONMENT
    ok = kernel32.CreateProcessW(
        exe_path,
        cmdline,
        None,
        None,
        True,  # bInheritHandles=True，仅白名单中的 NUL 句柄会被继承
        flags,
        ctypes.cast(env_ptr, ctypes.c_void_p) if env_ptr else None,
        work_dir,
        ctypes.byref(siex),
        ctypes.byref(pi),
    )
    if attr_initialized:
        kernel32.DeleteProcThreadAttributeList(siex.lpAttributeList)
    if not ok:
        if h_nul_r:
            kernel32.CloseHandle(h_nul_r)
        if h_nul_w:
            kernel32.CloseHandle(h_nul_w)
        raise OSError(f"CreateProcessW 失败 (err={ctypes.get_last_error()})，可能被杀毒软件或策略拦截。")

    try:
        ranges_count, bytes_written = apply_memory_patch_to_process(pi.hProcess, pi.dwProcessId, orig, patched)
        # 恢复主线程运行
        if kernel32.ResumeThread(pi.hThread) == 0xFFFFFFFF:
            raise OSError(f"ResumeThread 失败: {ctypes.get_last_error()}")
        stats["ranges_written"] = ranges_count
        stats["bytes_written_to_memory"] = bytes_written
        stats["pid"] = pi.dwProcessId
        return stats, pi.dwProcessId
    except Exception as e:
        # 出错则终止挂起的子进程，避免僵尸进程
        kernel32.TerminateProcess(pi.hProcess, 1)
        raise e
    finally:
        kernel32.CloseHandle(pi.hThread)
        kernel32.CloseHandle(pi.hProcess)
        if h_nul_r:
            kernel32.CloseHandle(h_nul_r)
        if h_nul_w:
            kernel32.CloseHandle(h_nul_w)


if __name__ == "__main__":
    import time
    t0 = time.time()
    stats, pid = launch_patched_ollama(r"E:\Ollama\ollama app.exe")
    print(f"Launched in {time.time()-t0:.2f}s, pid={pid}")
    print(stats)
