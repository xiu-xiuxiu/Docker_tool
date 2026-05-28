from __future__ import annotations

from pathlib import Path
import sys
import threading
import tkinter as tk
import tkinter.font as tkfont
import webbrowser
from tkinter import messagebox, ttk

from .console import ConsoleWriter
from .constants import (
    APP_TITLE,
    DOCKER_GROUP_FIX_TERMINAL_NOTICE,
    GROUP_MATCH_LABELS,
    IDLE_STATUS_DETAIL,
    IDLE_STATUS_TITLE,
    STATE_ROW_TAGS,
)
from .group_rules import GroupRuleStore, clone_default_group_rules
from .helpers import (
    format_ports,
    format_state,
    format_status_detail,
    get_container_group,
    get_error_panel_content,
    get_preferred_browser_port,
)
from .services import DockerCommandError, DockerService


class DockerStarterApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title(APP_TITLE)
        self.root.geometry("1380x820")
        self.root.minsize(980, 620)

        self.status_var = tk.StringVar(value=IDLE_STATUS_TITLE)
        self.status_detail_var = tk.StringVar(value=IDLE_STATUS_DETAIL)
        self.search_var = tk.StringVar()
        self.service = DockerService()
        self.group_rule_store = GroupRuleStore()
        self.group_rules = self.group_rule_store.load()
        self.console_writer = ConsoleWriter()
        self.containers: list[dict[str, str]] = []
        self.container_name_by_item_id: dict[str, str] = {}
        self.container_by_item_id: dict[str, dict[str, str]] = {}
        self.task_running = False
        self.context_menu: tk.Menu | None = None
        self.status_reset_job: str | None = None
        self.pending_success_status: tuple[str, str] | None = None
        self.error_fix_command: str | None = None
        self.startup_load_pending = True
        self.modal_dialogs: list[tk.Toplevel] = []

        self.console_writer.ensure_console()
        self.service.set_console_writer(self.console_writer)
        self.configure_styles()
        self.build_ui()
        self.apply_window_icon()
        self.center_window(self.root)
        self.root.bind("<Unmap>", self.on_root_unmap, add="+")
        self.root.bind("<Map>", self.on_root_map, add="+")
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)
        self.show_startup_state()
        self.root.after(150, self.console_writer.minimize_console)
        self.root.after(80, self.refresh_containers)

    def configure_styles(self) -> None:
        default_font = tkfont.nametofont("TkDefaultFont")
        text_font = tkfont.nametofont("TkTextFont")
        heading_font = tkfont.nametofont("TkHeadingFont")
        menu_font = tkfont.nametofont("TkMenuFont")

        default_font.configure(size=12)
        text_font.configure(size=12)
        heading_font.configure(size=12)
        menu_font.configure(size=12)

        style = ttk.Style(self.root)
        style.configure("TLabel", font=(default_font.actual("family"), 12))
        style.configure("TButton", font=(default_font.actual("family"), 12), padding=(10, 7))
        style.configure("TEntry", font=(text_font.actual("family"), 12), padding=(6, 5))
        style.configure("Treeview", font=(text_font.actual("family"), 12), rowheight=30)
        style.configure("Treeview.Heading", font=(heading_font.actual("family"), 12, "bold"))
        style.configure("StatusTitle.TLabel", font=(heading_font.actual("family"), 14, "bold"))
        style.configure("StatusDetail.TLabel", font=(text_font.actual("family"), 12))

    def build_ui(self) -> None:
        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(1, weight=1)

        top_frame = ttk.Frame(self.root, padding=12)
        top_frame.grid(row=0, column=0, sticky="ew")
        top_frame.columnconfigure(1, weight=1)

        ttk.Label(top_frame, text="当前工具固定使用默认 WSL 环境中的 Docker").grid(row=0, column=0, sticky="w")

        ttk.Label(top_frame, text="搜索容器").grid(row=1, column=0, sticky="w", pady=(10, 0))
        search_entry = ttk.Entry(top_frame, textvariable=self.search_var)
        search_entry.grid(row=1, column=1, sticky="ew", padx=(8, 0), pady=(10, 0))
        ttk.Button(top_frame, text="管理分组", command=self.open_group_rules_dialog).grid(row=1, column=2, sticky="e", padx=(8, 0), pady=(10, 0))
        self.search_var.trace_add("write", self.on_search_changed)

        self.status_banner = tk.Frame(top_frame, bg="#e8f1ff", padx=12, pady=10)
        self.status_banner.grid(row=2, column=0, columnspan=3, sticky="ew", pady=(12, 0))
        self.status_banner.columnconfigure(0, weight=1)

        self.status_title_label = tk.Label(
            self.status_banner,
            textvariable=self.status_var,
            bg="#e8f1ff",
            fg="#0f3d91",
            font=("Segoe UI", 14, "bold"),
            anchor="w",
        )
        self.status_title_label.grid(row=0, column=0, sticky="w")

        self.status_detail_label = tk.Label(
            self.status_banner,
            textvariable=self.status_detail_var,
            bg="#e8f1ff",
            fg="#294a7a",
            font=("Segoe UI", 12),
            anchor="w",
        )
        self.status_detail_label.grid(row=1, column=0, sticky="w", pady=(4, 0))

        self.progress = ttk.Progressbar(top_frame, mode="indeterminate")
        self.progress.grid(row=3, column=0, columnspan=3, sticky="ew", pady=(8, 0))

        self.content_frame = ttk.Frame(self.root, padding=(12, 0, 12, 12))
        self.content_frame.grid(row=1, column=0, sticky="nsew")
        self.content_frame.columnconfigure(0, weight=1)
        self.content_frame.rowconfigure(0, weight=1)

        self.error_panel = ttk.Frame(self.root, padding=(24, 12, 24, 24))
        self.error_panel.grid(row=1, column=0, sticky="nsew")
        self.error_panel.columnconfigure(0, weight=1)
        self.error_panel.rowconfigure(0, weight=1)

        self.loading_panel = ttk.Frame(self.root, padding=(24, 12, 24, 24))
        self.loading_panel.grid(row=1, column=0, sticky="nsew")
        self.loading_panel.columnconfigure(0, weight=1)
        self.loading_panel.rowconfigure(0, weight=1)

        loading_card = tk.Frame(self.loading_panel, bg="#eef6ff", highlightbackground="#8ab4f8", highlightthickness=1, padx=28, pady=28)
        loading_card.grid(row=0, column=0, sticky="n", pady=(24, 0))
        loading_card.grid_columnconfigure(0, weight=1)

        self.loading_panel_title_var = tk.StringVar(value="正在准备 Docker 环境")
        self.loading_panel_detail_var = tk.StringVar(value="首次打开时，Windows 可能需要先唤醒 WSL 和 Docker，请稍候。")

        tk.Label(
            loading_card,
            textvariable=self.loading_panel_title_var,
            bg="#eef6ff",
            fg="#0f3d91",
            font=("Segoe UI", 16, "bold"),
            anchor="w",
            justify="left",
        ).grid(row=0, column=0, sticky="ew")

        tk.Label(
            loading_card,
            textvariable=self.loading_panel_detail_var,
            bg="#eef6ff",
            fg="#294a7a",
            font=("Segoe UI", 12),
            anchor="w",
            justify="left",
            wraplength=780,
        ).grid(row=1, column=0, sticky="ew", pady=(12, 0))

        self.loading_step_labels: list[tk.Label] = []
        for row_index, step_text in enumerate(
            [
                "1. 正在唤醒 WSL 环境...",
                "2. 等待 Docker 返回容器列表",
                "3. 准备渲染容器分组",
            ],
            start=2,
        ):
            step_label = tk.Label(
                loading_card,
                text=step_text,
                bg="#eef6ff",
                fg="#6b7d99",
                font=("Segoe UI", 11, "bold" if row_index == 2 else "normal"),
                anchor="w",
                justify="left",
                wraplength=780,
            )
            step_label.grid(row=row_index, column=0, sticky="ew", pady=(10 if row_index == 2 else 6, 0))
            self.loading_step_labels.append(step_label)

        ttk.Button(self.loading_panel, text="继续等待并刷新", command=self.refresh_containers).grid(row=1, column=0, sticky="w", pady=(16, 0))

        error_card = tk.Frame(self.error_panel, bg="#fff7ed", highlightbackground="#f59e0b", highlightthickness=1, padx=24, pady=24)
        error_card.grid(row=0, column=0, sticky="n", pady=(24, 0))
        error_card.grid_columnconfigure(0, weight=1)

        self.error_panel_title_var = tk.StringVar(value="当前无法读取 Docker 容器")
        self.error_panel_detail_var = tk.StringVar(value="请检查 Docker 与 WSL 状态后重试。")

        tk.Label(
            error_card,
            textvariable=self.error_panel_title_var,
            bg="#fff7ed",
            fg="#9a4d00",
            font=("Segoe UI", 16, "bold"),
            anchor="w",
            justify="left",
        ).grid(row=0, column=0, sticky="ew")

        tk.Label(
            error_card,
            textvariable=self.error_panel_detail_var,
            bg="#fff7ed",
            fg="#7a531f",
            font=("Segoe UI", 12),
            anchor="w",
            justify="left",
            wraplength=760,
        ).grid(row=1, column=0, sticky="ew", pady=(12, 0))

        self.error_fix_button = ttk.Button(self.error_panel, text="打开修复终端", command=self.open_error_fix_terminal)
        self.error_fix_button.grid(row=1, column=0, sticky="w", pady=(16, 0))
        ttk.Button(self.error_panel, text="重新读取", command=self.refresh_containers).grid(row=1, column=0, sticky="w", padx=(140, 0), pady=(16, 0))

        columns = ("ports", "state", "status")
        self.tree = ttk.Treeview(self.content_frame, columns=columns, show="tree headings", height=16)
        self.tree.heading("#0", text="分组 / 容器")
        self.tree.heading("ports", text="端口")
        self.tree.heading("state", text="状态")
        self.tree.heading("status", text="详情")
        self.tree.column("#0", width=260, anchor="w")
        self.tree.column("ports", width=140, anchor="center")
        self.tree.column("state", width=110, anchor="center")
        self.tree.column("status", width=500, anchor="w")
        self.tree.grid(row=0, column=0, sticky="nsew")
        self.tree.tag_configure("group_row", foreground="#1f2937", font=("Segoe UI", 12, "bold"))
        self.tree.tag_configure("state_created", foreground="#8b5e00")
        self.tree.tag_configure("state_running", foreground="#0f6b33", background="#eef9f1", font=("Segoe UI", 12, "bold"))
        self.tree.tag_configure("state_restarting", foreground="#b35a00")
        self.tree.tag_configure("state_paused", foreground="#7a3db8")
        self.tree.tag_configure("state_exited", foreground="#6b7280")
        self.tree.tag_configure("state_dead", foreground="#c62828")
        self.tree.bind("<Button-1>", self.on_tree_click, add="+")
        self.tree.bind("<Double-1>", self.on_tree_double_click, add="+")
        self.tree.bind("<Button-3>", self.on_tree_right_click, add="+")

        self.context_menu = tk.Menu(self.root, tearoff=False, font=("Segoe UI", 12))

        scrollbar = ttk.Scrollbar(self.content_frame, orient="vertical", command=self.tree.yview)
        scrollbar.grid(row=0, column=1, sticky="ns")
        self.tree.configure(yscrollcommand=scrollbar.set)

        self.action_frame = ttk.Frame(self.root, padding=(12, 0, 12, 12))
        self.action_frame.grid(row=2, column=0, sticky="ew")

        self.start_button = ttk.Button(self.action_frame, text="启动选中容器", command=self.start_selected_container)
        self.start_button.pack(side="left")
        self.stop_button = ttk.Button(self.action_frame, text="停止选中容器", command=self.stop_selected_container)
        self.stop_button.pack(side="left", padx=(8, 0))
        self.exec_button = ttk.Button(self.action_frame, text="进入容器终端", command=self.open_selected_container_shell)
        self.exec_button.pack(side="left", padx=(8, 0))
        self.refresh_button = ttk.Button(self.action_frame, text="刷新容器列表", command=self.refresh_containers)
        self.refresh_button.pack(side="left", padx=(8, 0))
        ttk.Label(self.action_frame, textvariable=self.status_var).pack(side="right")
        self.loading_panel.grid_remove()
        self.error_panel.grid_remove()

    def set_busy(self, busy: bool) -> None:
        self.task_running = busy
        state = "disabled" if busy else "normal"
        self.start_button.configure(state=state)
        self.stop_button.configure(state=state)
        self.exec_button.configure(state=state)
        self.refresh_button.configure(state=state)
        if busy:
            self.progress.start(12)
        else:
            self.progress.stop()

    def set_loading_steps(self, current_step: str) -> None:
        step_map = {
            "wsl": (
                ("1. 正在唤醒 WSL 环境...", "active"),
                ("2. 等待 Docker 返回容器列表", "pending"),
                ("3. 准备渲染容器分组", "pending"),
            ),
            "docker": (
                ("1. 已唤醒 WSL 环境", "done"),
                ("2. 正在读取 Docker 容器列表...", "active"),
                ("3. 准备渲染容器分组", "pending"),
            ),
            "render": (
                ("1. 已唤醒 WSL 环境", "done"),
                ("2. 已读取 Docker 容器列表", "done"),
                ("3. 正在渲染容器分组...", "active"),
            ),
        }
        palette = {
            "done": "#1f7a3e",
            "active": "#b85c00",
            "pending": "#6b7d99",
        }
        steps = step_map.get(current_step, step_map["wsl"])
        for label, (text, state) in zip(self.loading_step_labels, steps):
            label.configure(text=text, fg=palette[state], font=("Segoe UI", 11, "bold" if state == "active" else "normal"))

    def show_idle_status(self) -> None:
        self.set_status(IDLE_STATUS_TITLE, IDLE_STATUS_DETAIL, accent="info")

    def apply_window_icon(self) -> None:
        if getattr(sys, "frozen", False):
            base_dir = Path(getattr(sys, "_MEIPASS", Path(sys.executable).resolve().parent))
        else:
            base_dir = Path(__file__).resolve().parents[2]

        icon_path = base_dir / "assets" / "docker_start.ico"
        if not icon_path.exists():
            return

        try:
            self.root.iconbitmap(default=str(icon_path))
        except tk.TclError:
            return

    def center_window(self, window: tk.Misc, parent: tk.Misc | None = None) -> None:
        window.update_idletasks()
        width = max(window.winfo_width(), window.winfo_reqwidth())
        height = max(window.winfo_height(), window.winfo_reqheight())
        screen_width = window.winfo_screenwidth()
        screen_height = window.winfo_screenheight()

        if parent is not None and parent.winfo_exists() and parent.winfo_ismapped():
            parent.update_idletasks()
            x = parent.winfo_rootx() + max((parent.winfo_width() - width) // 2, 24)
            y = parent.winfo_rooty() + max((parent.winfo_height() - height) // 4, 16)
        else:
            x = max((screen_width - width) // 2, 24)
            y = max((screen_height - height) // 5, 24)

        max_x = max(screen_width - width - 24, 24)
        max_y = max(screen_height - height - 48, 24)
        x = min(max(x, 24), max_x)
        y = min(max(y, 24), max_y)

        window.geometry(f"{width}x{height}+{x}+{y}")

    def register_modal_dialog(self, dialog: tk.Toplevel) -> None:
        self.modal_dialogs.append(dialog)
        dialog.bind("<Destroy>", lambda _event, current=dialog: self.unregister_modal_dialog(current), add="+")

    def unregister_modal_dialog(self, dialog: tk.Toplevel) -> None:
        self.modal_dialogs = [current for current in self.modal_dialogs if current.winfo_exists() and current != dialog]

    def on_root_unmap(self, event: tk.Event) -> None:
        if event.widget is not self.root or self.root.state() != "iconic":
            return

        for dialog in list(self.modal_dialogs):
            if not dialog.winfo_exists():
                self.unregister_modal_dialog(dialog)
                continue
            if dialog.grab_current() == dialog:
                dialog.grab_release()
            dialog.withdraw()

    def on_root_map(self, event: tk.Event) -> None:
        if event.widget is not self.root or self.root.state() == "iconic":
            return

        for dialog in list(self.modal_dialogs):
            if not dialog.winfo_exists():
                self.unregister_modal_dialog(dialog)
                continue
            dialog.deiconify()
            self.center_window(dialog, self.root)
            dialog.lift()
            dialog.focus_force()
            dialog.grab_set()

    def set_main_content_visible(self, visible: bool) -> None:
        if visible:
            self.content_frame.grid()
            self.action_frame.grid()
            self.loading_panel.grid_remove()
            self.error_panel.grid_remove()
            return

        self.content_frame.grid_remove()
        self.action_frame.grid_remove()

    def show_loading_panel(self, title: str, detail: str) -> None:
        self.loading_panel_title_var.set(title)
        self.loading_panel_detail_var.set(detail)
        self.set_loading_steps("wsl")
        self.content_frame.grid_remove()
        self.action_frame.grid_remove()
        self.error_panel.grid_remove()
        self.loading_panel.grid()

    def show_startup_state(self) -> None:
        self.show_loading_panel(
            "正在准备 Docker 环境",
            "首次打开时，Windows 可能需要先唤醒 WSL，再等待 Docker 返回容器列表，所以会比平时慢一些。界面已经启动完成，读取完成后会自动显示。",
        )
        self.set_status("启动中", "正在唤醒 WSL 和读取容器列表，请稍候...", accent="info")

    def show_error_panel(self, message: str) -> None:
        title, detail, fix_command = get_error_panel_content(message)
        self.error_fix_command = fix_command
        self.error_panel_title_var.set(title)
        self.error_panel_detail_var.set(detail)
        self.error_fix_button.configure(state="normal" if fix_command else "disabled")
        self.content_frame.grid_remove()
        self.action_frame.grid_remove()
        self.error_panel.grid()

    def open_error_fix_terminal(self) -> None:
        if not self.error_fix_command:
            return

        try:
            self.service.open_docker_group_fix_terminal()
        except DockerCommandError as exc:
            self.set_status("打开失败", str(exc), accent="error")
            messagebox.showerror("打开修复终端失败", str(exc))
            return

        self.set_status("已打开修复终端", DOCKER_GROUP_FIX_TERMINAL_NOTICE, accent="success", reset_after_ms=4000)

    def schedule_idle_status(self, delay_ms: int = 3500) -> None:
        if self.status_reset_job is not None:
            self.root.after_cancel(self.status_reset_job)
        self.status_reset_job = self.root.after(delay_ms, self.on_idle_status_timeout)

    def on_idle_status_timeout(self) -> None:
        self.status_reset_job = None
        self.show_idle_status()

    def set_status(self, title: str, detail: str, accent: str = "info", reset_after_ms: int | None = None) -> None:
        accents = {
            "info": {"bg": "#e8f1ff", "title": "#0f3d91", "detail": "#294a7a"},
            "success": {"bg": "#eaf7ee", "title": "#146c2e", "detail": "#2f6b3f"},
            "warning": {"bg": "#fff4e5", "title": "#9a4d00", "detail": "#7a531f"},
            "error": {"bg": "#fdecec", "title": "#b42318", "detail": "#8a2f2f"},
        }
        if self.status_reset_job is not None:
            self.root.after_cancel(self.status_reset_job)
            self.status_reset_job = None
        colors = accents.get(accent, accents["info"])
        self.status_var.set(title)
        self.status_detail_var.set(detail)
        self.status_banner.configure(bg=colors["bg"])
        self.status_title_label.configure(bg=colors["bg"], fg=colors["title"])
        self.status_detail_label.configure(bg=colors["bg"], fg=colors["detail"])
        if reset_after_ms is not None:
            self.schedule_idle_status(reset_after_ms)

    def copy_to_clipboard(self, text: str, success_detail: str) -> None:
        self.root.clipboard_clear()
        self.root.clipboard_append(text)
        self.root.update_idletasks()
        self.set_status("已复制", success_detail, accent="success", reset_after_ms=2500)

    def show_usage_guidance(self, title: str, detail: str) -> None:
        self.set_status(title, detail, accent="warning")
        messagebox.showwarning(title, detail)

    def get_selected_container(self) -> dict[str, str] | None:
        selection = self.tree.selection()
        if not selection:
            return None

        return self.container_by_item_id.get(selection[0])

    def run_in_background(self, worker: callable, on_success: callable, on_error: callable) -> None:
        if self.task_running:
            return

        self.set_busy(True)

        def task() -> None:
            try:
                result = worker()
            except Exception as exc:
                self.root.after(0, lambda error=exc: self.finish_background(on_error, error))
                return

            self.root.after(0, lambda value=result: self.finish_background(on_success, value))

        threading.Thread(target=task, daemon=True).start()

    def finish_background(self, callback: callable, payload: object) -> None:
        self.set_busy(False)
        callback(payload)

    def on_tree_click(self, event: tk.Event) -> str | None:
        item_id = self.tree.identify_row(event.y)
        if not item_id or not item_id.startswith("group:"):
            return None

        region = self.tree.identify("region", event.x, event.y)
        if region not in {"tree", "cell"}:
            return None

        is_open = self.tree.item(item_id, "open")
        self.tree.item(item_id, open=not is_open)
        self.tree.selection_set(item_id)
        return "break"

    def refresh_containers(self) -> None:
        if self.task_running:
            return

        if self.startup_load_pending and not self.containers:
            self.show_loading_panel(
                "正在准备 Docker 环境",
                "首次打开时，通常会先慢在 WSL 冷启动，然后才是 Docker 返回列表。读取完成后会自动切换到容器列表。",
            )
        elif self.startup_load_pending:
            self.set_loading_steps("wsl")
        self.set_status("刷新中", "正在读取最新容器列表，请稍候...", accent="info")
        self.set_loading_steps("docker")
        self.run_in_background(self.service.list_containers, self.on_refresh_success, self.on_refresh_error)

    def on_refresh_success(self, result: object) -> None:
        self.set_loading_steps("render")
        self.containers = list(result)
        self.startup_load_pending = False
        self.set_main_content_visible(True)
        self.populate_table()
        if self.pending_success_status is not None:
            title, detail = self.pending_success_status
            self.pending_success_status = None
            self.set_status(title, detail, accent="success", reset_after_ms=3500)
            return

        self.set_status("已完成", f"共加载 {len(self.containers)} 个容器", accent="success", reset_after_ms=3000)

    def on_refresh_error(self, error: object) -> None:
        self.containers = []
        self.populate_table()
        self.show_error_panel(str(error))
        self.set_status("读取失败", str(error), accent="error")
        if self.startup_load_pending:
            self.startup_load_pending = False
            messagebox.showerror("工具加载失败", str(error), parent=self.root)

    def on_search_changed(self, *args: object) -> None:
        self.populate_table()

    def populate_table(self) -> None:
        self.container_name_by_item_id.clear()
        self.container_by_item_id.clear()
        for item_id in self.tree.get_children():
            self.tree.delete(item_id)

        keyword = self.search_var.get().strip().lower()

        if keyword:
            self.populate_flat_results(keyword)
            return

        self.populate_grouped_results()

    def populate_grouped_results(self) -> None:
        grouped_containers: dict[str, list[dict[str, str]]] = {
            str(rule["name"]): [] for rule in self.group_rules if str(rule.get("name", "")).strip()
        }
        ungrouped_containers: list[dict[str, str]] = []

        for container in self.containers:
            group_name = get_container_group(container["name"], self.group_rules)
            if group_name is None:
                ungrouped_containers.append(container)
                continue
            grouped_containers[group_name].append(container)

        for rule in self.group_rules:
            group_name = str(rule.get("name", "")).strip()
            if not group_name:
                continue
            group_id = f"group:{group_name}"
            self.tree.insert("", "end", iid=group_id, text=group_name, open=True, tags=("group_row",))
            for container in self.sort_containers(grouped_containers[group_name]):
                self.insert_container_row(container, parent=group_id)

        if ungrouped_containers:
            group_id = "group:ungrouped"
            self.tree.insert("", "end", iid=group_id, text="未分组", open=True, tags=("group_row",))
            for container in self.sort_containers(ungrouped_containers):
                self.insert_container_row(container, parent=group_id)

    def open_group_rules_dialog(self) -> None:
        dialog = tk.Toplevel(self.root)
        dialog.title("分组管理")
        dialog.geometry("980x680")
        dialog.minsize(860, 600)
        dialog.transient(self.root)
        dialog.grab_set()
        dialog.resizable(True, True)
        self.register_modal_dialog(dialog)

        rules = [
            {
                "name": str(rule.get("name", "")),
                "match": str(rule.get("match", "contains")),
                "patterns": [str(pattern) for pattern in rule.get("patterns", []) if str(pattern).strip()],
            }
            for rule in self.group_rules
        ]
        selected_rule_index: int | None = None
        match_label_to_value = {label: value for value, label in GROUP_MATCH_LABELS.items()}

        dialog.columnconfigure(0, weight=1)
        dialog.rowconfigure(1, weight=1)

        header = ttk.Frame(dialog, padding=(16, 16, 16, 8))
        header.grid(row=0, column=0, sticky="ew")
        header.columnconfigure(0, weight=1)
        ttk.Label(header, text="管理容器分组", style="StatusTitle.TLabel").grid(row=0, column=0, sticky="w")
        ttk.Label(
            header,
            text="例如新增 dealer 分组：组名填 dealer，匹配方式选择前缀匹配，关键字填 dealer。",
        ).grid(row=1, column=0, sticky="w", pady=(6, 0))
        ttk.Label(header, text="上方列表支持直接拖动排序，保存后会按当前顺序显示分组。").grid(row=2, column=0, sticky="w", pady=(6, 0))
        drag_feedback_var = tk.StringVar(value="提示：按住分组行上下拖动，可立即看到顺序变化。")
        drag_feedback_label = tk.Label(
            header,
            textvariable=drag_feedback_var,
            bg="#fff4e5",
            fg="#9a4d00",
            font=("Segoe UI", 11, "bold"),
            anchor="w",
            padx=12,
            pady=8,
        )
        drag_feedback_label.grid(row=3, column=0, sticky="ew", pady=(10, 0))

        content = ttk.Frame(dialog, padding=(16, 0, 16, 0))
        content.grid(row=1, column=0, sticky="nsew")
        content.columnconfigure(0, weight=1)
        content.rowconfigure(0, weight=1)

        rule_tree = ttk.Treeview(content, columns=("name", "match", "patterns"), show="headings", height=12)
        rule_tree.heading("name", text="分组名")
        rule_tree.heading("match", text="匹配方式")
        rule_tree.heading("patterns", text="关键字")
        rule_tree.column("name", width=180, anchor="w")
        rule_tree.column("match", width=140, anchor="center")
        rule_tree.column("patterns", width=520, anchor="w")
        rule_tree.grid(row=0, column=0, sticky="nsew")
        rule_tree.tag_configure("dragging_rule", background="#fff1d6", foreground="#8a4b08")
        rule_tree.tag_configure("drop_target_rule", background="#ffe2b8", foreground="#7a3f00")

        scrollbar = ttk.Scrollbar(content, orient="vertical", command=rule_tree.yview)
        scrollbar.grid(row=0, column=1, sticky="ns")
        rule_tree.configure(yscrollcommand=scrollbar.set)

        form = ttk.LabelFrame(dialog, text="新增或更新规则", padding=16)
        form.grid(row=2, column=0, sticky="ew", padx=16, pady=(12, 0))
        form.columnconfigure(1, weight=1)

        name_var = tk.StringVar()
        match_var = tk.StringVar(value=GROUP_MATCH_LABELS["prefix"])
        patterns_var = tk.StringVar()

        ttk.Label(form, text="分组名").grid(row=0, column=0, sticky="w")
        ttk.Entry(form, textvariable=name_var).grid(row=0, column=1, sticky="ew", padx=(8, 0))
        ttk.Label(form, text="匹配方式").grid(row=1, column=0, sticky="w", pady=(12, 0))
        match_combobox = ttk.Combobox(
            form,
            textvariable=match_var,
            values=list(GROUP_MATCH_LABELS.values()),
            state="readonly",
        )
        match_combobox.grid(row=1, column=1, sticky="w", padx=(8, 0), pady=(12, 0))
        ttk.Label(form, text="关键字").grid(row=2, column=0, sticky="w", pady=(12, 0))
        ttk.Entry(form, textvariable=patterns_var).grid(row=2, column=1, sticky="ew", padx=(8, 0), pady=(12, 0))
        ttk.Label(form, text="多个关键字请用英文逗号分隔，例如 dealer,dealer-api").grid(row=3, column=1, sticky="w", pady=(6, 0))

        footer = ttk.Frame(dialog, padding=16)
        footer.grid(row=3, column=0, sticky="ew")
        footer.columnconfigure(0, weight=1)

        ttk.Label(footer, text=f"配置文件位置：{self.group_rule_store.config_path}").grid(row=0, column=0, sticky="w")

        button_bar = ttk.Frame(footer)
        button_bar.grid(row=1, column=0, sticky="ew", pady=(12, 0))

        dragged_rule_index: int | None = None
        drop_target_rule_index: int | None = None

        def refresh_rule_tree(selected_index: int | None = None) -> None:
            for item_id in rule_tree.get_children():
                rule_tree.delete(item_id)

            for index, rule in enumerate(rules):
                match_mode = str(rule.get("match", "contains"))
                tags: tuple[str, ...] = ()
                if dragged_rule_index is not None and index == dragged_rule_index:
                    tags = ("dragging_rule",)
                elif drop_target_rule_index is not None and index == drop_target_rule_index:
                    tags = ("drop_target_rule",)
                rule_tree.insert(
                    "",
                    "end",
                    iid=str(index),
                    values=(
                        str(rule.get("name", "")),
                        GROUP_MATCH_LABELS.get(match_mode, match_mode),
                        ", ".join(str(pattern) for pattern in rule.get("patterns", [])),
                    ),
                    tags=tags,
                )

            if selected_index is not None and 0 <= selected_index < len(rules):
                selection_id = str(selected_index)
                rule_tree.selection_set(selection_id)
                rule_tree.focus(selection_id)

        def load_rule_into_form(rule_index: int | None) -> None:
            if rule_index is None or not (0 <= rule_index < len(rules)):
                return

            rule = rules[rule_index]
            match_mode = str(rule.get("match", "contains"))
            name_var.set(str(rule.get("name", "")))
            match_var.set(GROUP_MATCH_LABELS.get(match_mode, match_mode))
            patterns_var.set(", ".join(str(pattern) for pattern in rule.get("patterns", [])))

        def clear_form() -> None:
            nonlocal selected_rule_index
            selected_rule_index = None
            name_var.set("")
            match_var.set(GROUP_MATCH_LABELS["prefix"])
            patterns_var.set("")
            for item_id in rule_tree.selection():
                rule_tree.selection_remove(item_id)

        def on_rule_selected(_event: object | None = None) -> None:
            nonlocal selected_rule_index
            selection = rule_tree.selection()
            if not selection:
                return

            selected_rule_index = int(selection[0])
            load_rule_into_form(selected_rule_index)

        def move_rule(from_index: int, to_index: int) -> None:
            nonlocal selected_rule_index, dragged_rule_index, drop_target_rule_index
            if from_index == to_index or not (0 <= from_index < len(rules)) or not (0 <= to_index < len(rules)):
                return

            moved_rule = rules.pop(from_index)
            rules.insert(to_index, moved_rule)
            selected_rule_index = to_index
            dragged_rule_index = to_index
            drop_target_rule_index = to_index
            refresh_rule_tree(to_index)
            load_rule_into_form(to_index)
            drag_feedback_var.set(f"正在拖动：{moved_rule['name']}，当前位置第 {to_index + 1} 项。")

        def on_drag_start(event: tk.Event) -> None:
            nonlocal dragged_rule_index, selected_rule_index, drop_target_rule_index
            row_id = rule_tree.identify_row(event.y)
            if not row_id:
                clear_form()
                refresh_rule_tree()
                drag_feedback_var.set("已取消当前选中。现在可以直接填写下方表单来新增分组。")
                dragged_rule_index = None
                drop_target_rule_index = None
                return

            dragged_rule_index = int(row_id)
            selected_rule_index = dragged_rule_index
            drop_target_rule_index = dragged_rule_index
            rule_tree.selection_set(row_id)
            load_rule_into_form(dragged_rule_index)
            refresh_rule_tree(dragged_rule_index)
            drag_feedback_var.set(f"开始拖动：{rules[dragged_rule_index]['name']}，拖到目标位置后松手即可。")

        def on_drag_motion(event: tk.Event) -> str | None:
            nonlocal dragged_rule_index, drop_target_rule_index
            if dragged_rule_index is None:
                return None

            target_row_id = rule_tree.identify_row(event.y)
            if target_row_id:
                target_index = int(target_row_id)
            elif rules and event.y >= rule_tree.winfo_height() - 12:
                target_index = len(rules) - 1
            elif rules and event.y <= 12:
                target_index = 0
            else:
                return None

            drop_target_rule_index = target_index
            if target_index != dragged_rule_index:
                move_rule(dragged_rule_index, target_index)
            else:
                refresh_rule_tree(dragged_rule_index)
                drag_feedback_var.set(f"正在拖动：{rules[dragged_rule_index]['name']}，当前位置第 {dragged_rule_index + 1} 项。")

            return "break"

        def on_drag_end(_event: tk.Event) -> None:
            nonlocal dragged_rule_index, drop_target_rule_index
            if dragged_rule_index is not None:
                drag_feedback_var.set(f"拖动完成：{rules[dragged_rule_index]['name']} 当前位于第 {dragged_rule_index + 1} 项。")
            dragged_rule_index = None
            drop_target_rule_index = None
            refresh_rule_tree(selected_rule_index)

        def save_rule() -> None:
            nonlocal selected_rule_index
            name = name_var.get().strip()
            match_label = match_var.get().strip()
            match_mode = match_label_to_value.get(match_label, "")
            patterns = [item.strip().lower() for item in patterns_var.get().split(",") if item.strip()]

            if not name:
                messagebox.showwarning("分组信息不完整", "请先填写分组名。", parent=dialog)
                return

            if match_mode not in GROUP_MATCH_LABELS:
                messagebox.showwarning("匹配方式无效", "请选择有效的匹配方式。", parent=dialog)
                return

            if not patterns:
                messagebox.showwarning("分组信息不完整", "请至少填写一个关键字。", parent=dialog)
                return

            normalized_name = name.lower()
            for index, rule in enumerate(rules):
                if index == selected_rule_index:
                    continue
                if str(rule.get("name", "")).strip().lower() == normalized_name:
                    messagebox.showwarning("分组名重复", f"分组 {name} 已存在，请直接更新选中规则或更换名称。", parent=dialog)
                    return

            new_rule = {"name": name, "match": match_mode, "patterns": patterns}
            if selected_rule_index is None:
                rules.append(new_rule)
                selected_rule_index = len(rules) - 1
            else:
                rules[selected_rule_index] = new_rule

            refresh_rule_tree(selected_rule_index)
            load_rule_into_form(selected_rule_index)

        def delete_selected_rule() -> None:
            nonlocal selected_rule_index
            if selected_rule_index is None:
                messagebox.showwarning("未选择规则", "请先在上方列表中选择一条规则。", parent=dialog)
                return

            del rules[selected_rule_index]
            clear_form()
            refresh_rule_tree()

        def restore_defaults() -> None:
            nonlocal rules
            rules = clone_default_group_rules()
            clear_form()
            refresh_rule_tree()
            drag_feedback_var.set("已恢复默认分组顺序，可继续拖动调整。")

        def commit_rules() -> None:
            try:
                saved_rules = self.group_rule_store.save(rules)
            except OSError as exc:
                messagebox.showerror("保存失败", f"写入分组配置失败：{exc}", parent=dialog)
                return

            self.group_rules = saved_rules
            self.populate_table()
            self.set_status("分组已更新", f"已保存 {len(saved_rules)} 条分组规则", accent="success", reset_after_ms=3500)
            dialog.destroy()

        rule_tree.bind("<<TreeviewSelect>>", on_rule_selected)
        rule_tree.bind("<ButtonPress-1>", on_drag_start, add="+")
        rule_tree.bind("<B1-Motion>", on_drag_motion, add="+")
        rule_tree.bind("<ButtonRelease-1>", on_drag_end, add="+")

        ttk.Button(button_bar, text="新增或更新规则", command=save_rule).pack(side="left")
        ttk.Button(button_bar, text="删除选中规则", command=delete_selected_rule).pack(side="left", padx=(8, 0))
        ttk.Button(button_bar, text="恢复默认规则", command=restore_defaults).pack(side="left", padx=(8, 0))
        ttk.Button(button_bar, text="取消", command=dialog.destroy).pack(side="right")
        ttk.Button(button_bar, text="保存并关闭", command=commit_rules).pack(side="right", padx=(0, 8))

        refresh_rule_tree()
        dialog.wait_visibility()
        self.center_window(dialog, self.root)
        dialog.lift()
        dialog.focus_force()

    def sort_containers(self, containers: list[dict[str, str]]) -> list[dict[str, str]]:
        return sorted(
            containers,
            key=lambda container: (
                0 if container["state"].strip().lower() == "running" else 1,
                container["name"].lower(),
            ),
        )

    def populate_flat_results(self, keyword: str) -> None:
        for container in self.containers:
            ports_text = format_ports(container["ports"])
            state_text = format_state(container["state"])
            status_text = format_status_detail(container["status"])

            searchable_text = " ".join(
                [
                    container["name"].lower(),
                    ports_text.lower(),
                    state_text.lower(),
                    status_text.lower(),
                ]
            )
            if keyword not in searchable_text:
                continue

            self.insert_container_row(container)

    def insert_container_row(self, container: dict[str, str], parent: str = "") -> None:
        ports_text = format_ports(container["ports"])
        state_text = format_state(container["state"])
        status_text = format_status_detail(container["status"])
        state_key = container["state"].strip().lower()
        item_id = f"container:{container['name']}"
        self.container_name_by_item_id[item_id] = container["name"]
        self.container_by_item_id[item_id] = container
        display_name = f"[运行] {container['name']}" if state_key == "running" else container["name"]

        self.tree.insert(
            parent,
            "end",
            iid=item_id,
            text=display_name,
            values=(ports_text, state_text, status_text),
            tags=(STATE_ROW_TAGS.get(state_key, ""),),
        )

    def on_tree_double_click(self, event: tk.Event) -> str | None:
        item_id = self.tree.identify_row(event.y)
        if not item_id or not item_id.startswith("container:"):
            return None

        container = self.container_by_item_id.get(item_id)
        if not container:
            return None

        if container["state"].strip().lower() != "running":
            self.tree.selection_set(item_id)
            self.start_selected_container()
            return "break"

        browser_port = get_preferred_browser_port(container["ports"])
        if not browser_port:
            return None

        url = f"http://localhost:{browser_port}"
        webbrowser.open(url)
        self.set_status("已打开浏览器", f"已为 {container['name']} 打开 {url}", accent="success", reset_after_ms=3500)
        return "break"

    def open_selected_container_shell(self) -> None:
        container = self.get_selected_container()
        if not container:
            self.show_usage_guidance("未选择容器", "请先在列表中单击选中一个容器，然后再点击“进入容器终端”，或在该容器上右键选择对应操作。")
            return

        if container["state"].strip().lower() != "running":
            self.show_usage_guidance("无法进入容器", f"容器 {container['name']} 当前不是运行中状态。请先启动该容器，再进入容器终端。")
            return

        try:
            self.service.open_container_shell(container["name"])
        except DockerCommandError as exc:
            self.set_status("进入失败", str(exc), accent="error")
            messagebox.showerror("进入容器失败", str(exc))
            return

        self.set_status("已打开容器终端", f"已为 {container['name']} 打开交互终端，可直接执行容器内命令。", accent="success", reset_after_ms=3500)

    def open_selected_container_in_browser(self) -> None:
        container = self.get_selected_container()
        if not container or container["state"].strip().lower() != "running":
            self.show_usage_guidance("无法打开浏览器", "请先选中一个运行中的容器；如果容器还没启动，请先启动后再打开浏览器。")
            return

        browser_port = get_preferred_browser_port(container["ports"])
        if not browser_port:
            self.set_status("无法打开浏览器", f"容器 {container['name']} 没有可用的访问端口", accent="warning")
            messagebox.showwarning("无法打开浏览器", f"容器 {container['name']} 当前没有可用的主机端口映射，无法自动打开浏览器。")
            return

        url = f"http://localhost:{browser_port}"
        opened = False
        try:
            opened = bool(webbrowser.open(url))
        except Exception as exc:
            self.set_status("打开失败", f"尝试打开 {url} 时发生错误: {exc}", accent="error")
            messagebox.showerror("打开浏览器失败", f"尝试打开 {url} 时发生错误:\n{exc}")
            return

        if not opened:
            self.set_status("打开失败", f"系统没有成功打开 {url}", accent="warning")
            messagebox.showwarning("打开浏览器失败", f"系统没有成功打开 {url}。\n请确认默认浏览器可用，或手动复制该地址访问。")
            return

        self.set_status("已打开浏览器", f"已为 {container['name']} 打开 {url}", accent="success", reset_after_ms=3500)

    def show_selected_container_status(self) -> None:
        container = self.get_selected_container()
        if not container:
            return

        browser_port = get_preferred_browser_port(container["ports"])
        browser_url = f"http://localhost:{browser_port}" if browser_port else ""

        dialog = tk.Toplevel(self.root)
        dialog.title("容器状态详情")
        dialog.geometry("560x360")
        dialog.minsize(480, 280)
        dialog.transient(self.root)
        dialog.grab_set()
        dialog.resizable(True, True)
        self.register_modal_dialog(dialog)

        frame = ttk.Frame(dialog, padding=16)
        frame.pack(fill="both", expand=True)
        frame.columnconfigure(1, weight=1)
        frame.rowconfigure(3, weight=1)

        ttk.Label(frame, text="容器", style="StatusTitle.TLabel").grid(row=0, column=0, sticky="nw", padx=(0, 12))
        ttk.Label(frame, text=container["name"]).grid(row=0, column=1, sticky="nw")
        ttk.Label(frame, text="状态", style="StatusTitle.TLabel").grid(row=1, column=0, sticky="nw", padx=(0, 12), pady=(12, 0))
        ttk.Label(frame, text=format_state(container["state"])).grid(row=1, column=1, sticky="nw", pady=(12, 0))
        ttk.Label(frame, text="端口", style="StatusTitle.TLabel").grid(row=2, column=0, sticky="nw", padx=(0, 12), pady=(12, 0))
        ttk.Label(frame, text=format_ports(container["ports"])).grid(row=2, column=1, sticky="nw", pady=(12, 0))
        ttk.Label(frame, text="地址", style="StatusTitle.TLabel").grid(row=3, column=0, sticky="nw", padx=(0, 12), pady=(12, 0))
        ttk.Label(frame, text=browser_url or "无可用地址").grid(row=3, column=1, sticky="nw", pady=(12, 0))
        ttk.Label(frame, text="详情", style="StatusTitle.TLabel").grid(row=4, column=0, sticky="nw", padx=(0, 12), pady=(12, 0))
        detail_text = tk.Text(frame, height=7, wrap="word", font=("Segoe UI", 12), relief="solid", borderwidth=1)
        detail_text.insert("1.0", format_status_detail(container["status"]))
        detail_text.configure(state="disabled")
        detail_text.grid(row=4, column=1, sticky="nsew", pady=(12, 0))

        button_frame = ttk.Frame(dialog, padding=(16, 0, 16, 16))
        button_frame.pack(fill="x")
        ttk.Button(button_frame, text="复制容器名", command=lambda: self.copy_to_clipboard(container["name"], f"已复制容器名: {container['name']}"),).pack(side="left")
        ttk.Button(button_frame, text="复制地址", command=lambda: self.copy_to_clipboard(browser_url, f"已复制地址: {browser_url}"), state="normal" if browser_url else "disabled").pack(side="left", padx=(8, 0))
        ttk.Button(button_frame, text="关闭", command=dialog.destroy).pack(side="right")

        self.root.update_idletasks()
        self.center_window(dialog, self.root)
        dialog.focus_force()
        dialog.wait_visibility()
        dialog.lift()

    def on_tree_right_click(self, event: tk.Event) -> str | None:
        item_id = self.tree.identify_row(event.y)
        if not item_id or not item_id.startswith("container:"):
            return None

        container = self.container_by_item_id.get(item_id)
        if not container or self.context_menu is None:
            return None

        self.tree.selection_set(item_id)
        self.context_menu.delete(0, tk.END)

        state_key = container["state"].strip().lower()
        browser_port = get_preferred_browser_port(container["ports"])
        can_open_browser = state_key == "running" and bool(browser_port)
        self.context_menu.add_command(label="启动容器", command=self.start_selected_container, state="disabled" if state_key == "running" else "normal")
        self.context_menu.add_command(label="停止容器", command=self.stop_selected_container, state="normal" if state_key == "running" else "disabled")
        self.context_menu.add_command(label="打开浏览器", command=self.open_selected_container_in_browser, state="normal" if can_open_browser else "disabled")
        self.context_menu.add_command(label="进入容器终端", command=self.open_selected_container_shell, state="normal" if state_key == "running" else "disabled")
        self.context_menu.add_separator()
        self.context_menu.add_command(label="查看状态详情", command=self.show_selected_container_status)

        self.context_menu.tk_popup(event.x_root, event.y_root)
        self.context_menu.grab_release()
        return "break"

    def start_selected_container(self) -> None:
        if self.task_running:
            return

        selection = self.tree.selection()
        if not selection:
            self.show_usage_guidance("未选择容器", "请先在列表中单击选中一个容器，然后再点击“启动选中容器”，或在该容器上右键选择启动。")
            return

        selected_item = selection[0]
        container_name = self.container_name_by_item_id.get(selected_item)
        if not container_name:
            self.show_usage_guidance("不能启动分组", "当前选中的是分组标题。请展开分组后选择具体容器，再执行启动操作。")
            return

        self.set_status("启动中", f"正在启动容器 {container_name}...", accent="warning")
        self.run_in_background(lambda: self.service.start_container(container_name), self.on_start_success, self.on_start_error)

    def on_start_success(self, result: object) -> None:
        container_name = str(result)
        container = self.service.get_container(container_name)
        if container is not None and container["state"].strip().lower() != "running":
            self.containers = self.service.list_containers()
            self.populate_table()
            self.set_status("已退出", f"容器 {container_name} 启动后又退出了。当前状态: {format_status_detail(container['status'])}。这通常是容器主进程结束，不是工具自动关闭。", accent="warning")
            return

        self.pending_success_status = ("已启动", f"容器 {container_name} 已成功启动")
        self.refresh_containers()

    def on_start_error(self, error: object) -> None:
        self.set_status("启动失败", str(error), accent="error")
        messagebox.showerror("启动失败", str(error))

    def stop_selected_container(self) -> None:
        if self.task_running:
            return

        selection = self.tree.selection()
        if not selection:
            self.show_usage_guidance("未选择容器", "请先在列表中单击选中一个容器，然后再点击“停止选中容器”，或在该容器上右键选择停止。")
            return

        selected_item = selection[0]
        container_name = self.container_name_by_item_id.get(selected_item)
        if not container_name:
            self.show_usage_guidance("不能停止分组", "当前选中的是分组标题。请展开分组后选择具体容器，再执行停止操作。")
            return

        self.set_status("停止中", f"正在停止容器 {container_name}...", accent="warning")
        self.run_in_background(lambda: self.service.stop_container(container_name), self.on_stop_success, self.on_stop_error)

    def on_stop_success(self, result: object) -> None:
        self.pending_success_status = ("已停止", f"容器 {result} 已成功停止")
        self.refresh_containers()

    def on_stop_error(self, error: object) -> None:
        self.set_status("停止失败", str(error), accent="error")
        messagebox.showerror("停止失败", str(error))

    def on_close(self) -> None:
        self.console_writer.close()
        self.root.destroy()