"""
Ollama 汉化工具 —— 主入口
支持模式：
  1. 无参数：启动图形界面 (GUI)
  2. --launch：静默模式，直接以内存补丁方式启动中文 Ollama（供开机自启与桌面快捷方式调用）
"""
import os
import sys
import threading
import time
import traceback
from pathlib import Path

from sys_utils import (
    find_ollama_dir, stop_ollama_processes, is_app_running, get_ollama_version,
    is_autostart_zh, set_autostart_zh, create_desktop_shortcut, config_dir, load_config, save_config
)


def run_silent_launch():
    """静默启动模式：不弹 GUI，执行内存补丁并拉起中文 Ollama"""
    try:
        from mem_loader import launch_patched_ollama
        odir = find_ollama_dir()
        if not odir:
            raise RuntimeError("未找到 Ollama 安装目录，请打开汉化工具手动指定一次路径。")
        exe_path = odir / "ollama app.exe"
        stats, pid = launch_patched_ollama(str(exe_path))
        # 写一条成功日志备查
        log_file = config_dir() / "launch.log"
        with open(log_file, "a", encoding="utf-8") as f:
            f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} 已启动中文 Ollama (pid={pid}, 替换 {stats['total_edits']} 处)\n")
        return 0
    except Exception as e:
        err = f"{e}\n{traceback.format_exc()}"
        try:
            (config_dir() / "launch_error.log").write_text(err, encoding="utf-8")
        except Exception:
            pass
        try:
            import ctypes
            u32 = ctypes.windll.user32
            if hasattr(u32, "MessageBoxTimeoutW"):
                u32.MessageBoxTimeoutW(0, f"Ollama 中文启动失败：\n\n{e}", "Ollama 汉化工具", 0x10, 0, 15000)
            else:
                u32.MessageBoxW(0, f"Ollama 中文启动失败：\n\n{e}", "Ollama 汉化工具", 0x10)
        except Exception:
            pass
        return 1


def launch_official(ollama_dir):
    import subprocess
    exe = Path(ollama_dir) / "ollama app.exe"
    # DEVNULL 隔离标准句柄 + DETACHED_PROCESS，避免工具退出时连带关闭原版客户端
    subprocess.Popen(
        [str(exe)], cwd=str(ollama_dir),
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        creationflags=0x00000008,
    )


def start_gui():
    import tkinter as tk
    from tkinter import ttk, filedialog, messagebox, scrolledtext

    root = tk.Tk()
    root.title("Ollama 汉化工具")
    root.geometry("700x620")
    root.minsize(700, 620)
    root.configure(bg="#F3F5F9")

    # 设置图标（如果存在）
    try:
        icon_path = Path(sys.executable).with_suffix(".ico")
        for cand in [
            (Path(sys._MEIPASS) / "app.ico") if hasattr(sys, "_MEIPASS") else None,
            Path(__file__).resolve().parent / "app.ico",
        ]:
            if cand and cand.is_file():
                root.iconbitmap(str(cand))
                break
    except Exception:
        pass

    font_title = ("Microsoft YaHei UI", 18, "bold")
    font_sub = ("Microsoft YaHei UI", 10)
    font_h2 = ("Microsoft YaHei UI", 11, "bold")
    font_body = ("Microsoft YaHei UI", 10)
    font_btn = ("Microsoft YaHei UI", 11, "bold")

    # 顶部横幅
    header = tk.Frame(root, bg="#1E3A8A", height=96)
    header.pack(fill="x")
    header.pack_propagate(False)
    tk.Label(header, text="Ollama 汉化工具", font=font_title, fg="white", bg="#1E3A8A").place(x=28, y=18)
    tk.Label(header, text="内存级实时汉化  ·  不修改官方程序文件  ·  保留数字签名与安全防护", font=font_sub, fg="#DBEAFE", bg="#1E3A8A").place(x=30, y=58)

    # 状态卡片
    card = tk.Frame(root, bg="white", highlightbackground="#E2E8F0", highlightthickness=1)
    card.pack(fill="x", padx=22, pady=(20, 12))

    tk.Label(card, text="客户端信息", font=font_h2, fg="#0F172A", bg="white").grid(row=0, column=0, columnspan=3, sticky="w", padx=18, pady=(14, 8))

    tk.Label(card, text="安装目录：", font=font_body, fg="#475569", bg="white").grid(row=1, column=0, sticky="w", padx=(18, 4), pady=4)
    dir_var = tk.StringVar()
    dir_entry = tk.Entry(card, textvariable=dir_var, font=font_body, state="readonly", bg="#F8FAFC", fg="#0F172A", relief="flat", width=48)
    dir_entry.grid(row=1, column=1, sticky="w", pady=4)

    def browse_dir():
        d = filedialog.askdirectory(title="选择 Ollama 安装目录（包含 ollama app.exe 的文件夹）")
        if d:
            from sys_utils import _valid_ollama_dir
            v = _valid_ollama_dir(d)
            if not v:
                messagebox.showerror("目录无效", "所选目录下没有找到 ollama app.exe，请选择正确的安装目录。")
                return
            dir_var.set(str(v))
            cfg = load_config()
            cfg["ollama_dir"] = str(v)
            save_config(cfg)
            refresh_info()

    tk.Button(card, text="更改目录", font=font_body, command=browse_dir, bg="#EEF2FF", fg="#1D4ED8", activebackground="#DBEAFE", relief="flat", padx=10, pady=2, cursor="hand2").grid(row=1, column=2, padx=(8, 18), pady=4)

    tk.Label(card, text="版本 / 状态：", font=font_body, fg="#475569", bg="white").grid(row=2, column=0, sticky="w", padx=(18, 4), pady=(4, 14))
    status_var = tk.StringVar(value="检测中...")
    status_label = tk.Label(card, textvariable=status_var, font=font_body, fg="#0F172A", bg="white", anchor="w")
    status_label.grid(row=2, column=1, sticky="w", pady=(4, 14))

    # 当前保存路径初始化
    initial_dir = find_ollama_dir()
    if initial_dir:
        dir_var.set(str(initial_dir))

    def refresh_info():
        d = Path(dir_var.get()) if dir_var.get() else None
        if not d:
            dir_var.set(str(find_ollama_dir() or ""))
        cur_d = dir_var.get()
        if cur_d and Path(cur_d).is_dir():
            ver = get_ollama_version(cur_d)
            running = "运行中" if is_app_running() else "未运行"
            status_var.set(f"版本 v{ver}    |    客户端：{running}")
        else:
            status_var.set("未检测到 Ollama，请点击“更改目录”手动选择")

    refresh_info()

    def auto_refresh_status():
        refresh_info()
        root.after(5000, auto_refresh_status)
    root.after(5000, auto_refresh_status)

    # 日志标题与进度（放在日志框正上方）
    progress_var = tk.StringVar(value="就绪")
    lbl_row = tk.Frame(root, bg="#F3F5F9")
    lbl_row.pack(fill="x", padx=24, pady=(0, 4))
    tk.Label(lbl_row, text="运行日志", font=font_h2, fg="#0F172A", bg="#F3F5F9").pack(side="left")
    tk.Label(lbl_row, textvariable=progress_var, font=font_sub, fg="#2563EB", bg="#F3F5F9").pack(side="right")

    # 日志小部件（先创建供按钮回调使用）
    log_frame = tk.Frame(root, bg="white", highlightbackground="#E2E8F0", highlightthickness=1)
    log_frame.pack(fill="both", expand=True, padx=22, pady=(0, 12))

    log_text = scrolledtext.ScrolledText(log_frame, font=("Consolas", 9), bg="#F8FAFC", fg="#334155", relief="flat", height=7, state="disabled", wrap="word")
    log_text.pack(fill="both", expand=True, padx=10, pady=10)

    def log(msg):
        log_text.configure(state="normal")
        log_text.insert("end", f"[{time.strftime('%H:%M:%S')}] {msg}\n")
        log_text.see("end")
        log_text.configure(state="disabled")

    # 操作区容器
    ops = tk.Frame(root, bg="#F3F5F9")
    ops.pack(fill="x", padx=22, pady=(0, 10))

    busy_flag = {"busy": False}

    def set_busy(b):
        busy_flag["busy"] = b
        state = "disabled" if b else "normal"
        for btn in [btn_main, btn_official]:
            btn.configure(state=state)

    def do_patch_and_launch():
        if busy_flag["busy"]:
            return
        d = Path(dir_var.get()) if dir_var.get() else find_ollama_dir()
        if not d or not (d / "ollama app.exe").is_file():
            messagebox.showerror("找不到客户端", "请先点击“更改目录”指定 Ollama 安装位置。")
            return

        if is_app_running():
            if not messagebox.askyesno("重启以应用中文", "Ollama 当前正在运行。要让中文界面生效，需要重启 Ollama 桌面窗口。\n\n是否立即重启并汉化？"):
                return

        set_busy(True)
        progress_var.set("正在准备汉化补丁...")

        def worker():
            try:
                from mem_loader import launch_patched_ollama
                exe_file = d / "ollama app.exe"

                def progress(idx, total, name):
                    pct = int((idx / max(1, total)) * 100)
                    if pct % 10 == 0 or idx == total - 1:
                        root.after(0, lambda p=pct: progress_var.set(f"正在扫描并翻译界面资源... {p}%"))

                # 如果后端也未运行，直接全部干净关闭避免旧锁残留
                stop_ollama_processes(include_server=False)
                time.sleep(0.5)

                stats, pid = launch_patched_ollama(str(exe_file), progress_cb=progress)
                msg = f"中文 Ollama 已启动！(PID {pid})，共汉化界面文本 {stats['total_edits']} 处，托盘菜单 {stats.get('tray_menus_patched', 0)} 项。"
                log(msg)
                root.after(0, lambda: progress_var.set("汉化完成，客户端运行中。"))
                root.after(0, lambda: messagebox.showinfo("完成", f"中文 Ollama 已成功启动！\n\n汉化界面文本 {stats['total_edits']} 处\n托盘菜单同步汉化：{stats.get('tray_menus_patched', 0)} 项\n\n提示：直接关闭窗口后，可点击桌面“Ollama（中文）”快捷方式再次启动中文界面。"))
            except Exception as e:
                log(f"汉化启动失败：{e}")
                root.after(0, lambda: progress_var.set("汉化失败，请查看日志。"))
                root.after(0, lambda err=str(e): messagebox.showerror("汉化失败", f"启动过程中出现错误：\n\n{err}"))
            finally:
                root.after(0, lambda: set_busy(False))
                root.after(2000, refresh_info)

        threading.Thread(target=worker, daemon=True).start()

    def do_launch_official():
        d = Path(dir_var.get()) if dir_var.get() else find_ollama_dir()
        if not d:
            messagebox.showerror("找不到客户端", "请先指定 Ollama 安装位置。")
            return
        try:
            if is_app_running():
                if not messagebox.askyesno("重启官方原版", "需要关闭当前 Ollama 窗口并启动官方原版（英文），是否继续？"):
                    return
                stop_ollama_processes(include_server=False)
                time.sleep(1)
            launch_official(d)
            log("已启动官方原版 Ollama。")
        except Exception as e:
            messagebox.showerror("启动失败", str(e))

    btn_main = tk.Button(ops, text="一键汉化并启动 Ollama", font=font_btn, command=do_patch_and_launch, bg="#2563EB", fg="white", activebackground="#1D4ED8", activeforeground="white", relief="flat", height=2, cursor="hand2")
    btn_main.pack(fill="x")

    row2 = tk.Frame(ops, bg="#F3F5F9")
    row2.pack(fill="x", pady=(10, 6))
    btn_official = tk.Button(row2, text="启动官方原版（英文）", font=font_body, command=do_launch_official, bg="white", fg="#334155", relief="solid", bd=1, padx=14, pady=5, cursor="hand2")
    btn_official.pack(side="left", padx=(0, 10))

    def do_shortcut():
        try:
            d = Path(dir_var.get()) if dir_var.get() else find_ollama_dir()
            lnk = create_desktop_shortcut(d or Path.cwd())
            log(f"已创建桌面快捷方式：{lnk}")
            messagebox.showinfo("成功", f"已在桌面创建快捷方式：\n{lnk}\n\n以后双击该快捷方式即可直接启动中文界面 Ollama。")
        except Exception as e:
            messagebox.showerror("创建失败", str(e))

    tk.Button(row2, text="创建桌面中文快捷方式", font=font_body, command=do_shortcut, bg="white", fg="#1D4ED8", relief="solid", bd=1, padx=12, pady=5, cursor="hand2").pack(side="left", padx=(0, 10))

    def edit_dict():
        from mem_loader import ensure_user_dict
        p = ensure_user_dict()
        os.startfile(p)
        log(f"已用默认编辑器打开词典：{p}\n修改保存后，重新点击“一键汉化并启动”即可生效。")

    tk.Button(row2, text="编辑汉化词典", font=font_body, command=edit_dict, bg="white", fg="#334155", relief="solid", bd=1, padx=12, pady=5, cursor="hand2").pack(side="left")

    # 自启动复选框
    auto_var = tk.BooleanVar(value=is_autostart_zh())

    def on_toggle_autostart():
        d = Path(dir_var.get()) if dir_var.get() else find_ollama_dir()
        try:
            set_autostart_zh(d or Path.cwd(), auto_var.get())
            if auto_var.get():
                log("已开启开机中文自启（开机后由本工具自动注入中文界面）。")
            else:
                log("已关闭中文自启并恢复官方原版自启动项。")
        except Exception as e:
            auto_var.set(is_autostart_zh())
            messagebox.showerror("设置失败", str(e))

    tk.Checkbutton(ops, text="开机自动以中文界面启动 Ollama（接管官方自启项，取消勾选即恢复原版）", variable=auto_var, command=on_toggle_autostart, font=font_body, fg="#334155", bg="#F3F5F9", activebackground="#F3F5F9", selectcolor="white", anchor="w").pack(fill="x", pady=(4, 0))

    log("提示：本工具通过内存补丁汉化界面，不会改动磁盘上的 ollama app.exe，官方数字签名保持完好。")
    log("操作完成后可直接关闭本窗口；下次使用点击桌面“Ollama（中文）”快捷方式即可。")

    root.mainloop()


if __name__ == "__main__":
    if "--launch" in sys.argv:
        sys.exit(run_silent_launch())
    else:
        start_gui()
