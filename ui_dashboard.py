import csv
import importlib.util
import os
import queue
import subprocess
import sys
import threading
from collections import deque
from pathlib import Path

import tkinter as tk
from tkinter import messagebox, ttk


ROOT_DIR = Path(__file__).resolve().parent
LOG_PATH = ROOT_DIR / "logs" / "log.txt"
REPORT_FILES = {
    "applied": ROOT_DIR / "all excels" / "all_applied_applications_history.csv",
    "failed": ROOT_DIR / "all excels" / "all_failed_applications_history.csv",
    "naukri": ROOT_DIR / "all excels" / "naukri_jobs_history.csv",
    "internet": ROOT_DIR / "all excels" / "internet_jobs_history.csv",
    "referrals": ROOT_DIR / "all excels" / "linkedin_referral_tracker.csv",
}

MAX_TABLE_ROWS = 250
MAX_LOG_LINES = 400
POLL_INTERVAL_MS = 250
REFRESH_INTERVAL_MS = 4000
CREDIT_TEXT = "Designed and Developed by Anurag Singh"


class AutoApplyDashboard(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title("AutoApply Dashboard")
        self.geometry("1400x900")
        self.minsize(1100, 720)

        self.process: subprocess.Popen | None = None
        self.output_queue: queue.Queue[str] = queue.Queue()
        self.reader_thread: threading.Thread | None = None

        self.status_var = tk.StringVar(value="Idle")
        self.last_run_var = tk.StringVar(value="Never")
        self.platform_mode_var = tk.StringVar(value="Ask via popup")
        self.referral_mode_var = tk.StringVar(value="Referrals: OFF")
        self.applied_count_var = tk.StringVar(value="0")
        self.failed_count_var = tk.StringVar(value="0")
        self.naukri_count_var = tk.StringVar(value="0")
        self.internet_count_var = tk.StringVar(value="0")
        self.referral_count_var = tk.StringVar(value="0")
        self.referrals_for_next_run = False
        self.referral_toggle_button: ttk.Button | None = None

        self.platform_mode_map = {
            "Ask via popup": None,
            "All (LinkedIn + Naukri + Internet)": "all",
            "All (LinkedIn + Naukri)": "linkedin+naukri",
            "LinkedIn only": "linkedin",
            "Naukri only": "naukri",
            "Internet only": "internet",
            "LinkedIn + Naukri": "linkedin+naukri",
            "LinkedIn + Internet": "linkedin+internet",
            "Naukri + Internet": "naukri+internet",
        }

        self.tables: dict[str, ttk.Treeview] = {}
        self.log_text: tk.Text | None = None
        self._report_cache: dict[str, dict] = {}
        self._log_cache: dict = {"mtime": None, "text": "No logs found yet."}

        self._build_ui()
        self.refresh_reports_and_logs()

        self.after(POLL_INTERVAL_MS, self._poll_process_output)
        self.after(REFRESH_INTERVAL_MS, self._periodic_refresh)
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    def _load_secrets_config(self) -> dict:
        secrets_path = ROOT_DIR / "config" / "secrets.py"
        if not secrets_path.exists():
            return {}
        try:
            spec = importlib.util.spec_from_file_location("dashboard_secrets", secrets_path)
            if not spec or not spec.loader:
                return {}
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            return {
                "username": getattr(module, "username", ""),
                "password": getattr(module, "password", ""),
                "naukri_username": getattr(module, "naukri_username", ""),
                "naukri_password": getattr(module, "naukri_password", ""),
            }
        except Exception:
            return {}

    def _is_placeholder_credential(self, value: str) -> bool:
        v = str(value or "").strip().lower()
        return v in {
            "",
            "username@example.com",
            "example@email.com",
            "example_password",
            "password",
        }

    def _validate_credentials_for_mode(self, selected_platform: str | None) -> bool:
        # In popup mode user will choose platform at runtime; do not block dashboard launch.
        if selected_platform is None:
            return True

        secrets = self._load_secrets_config()
        if not secrets:
            messagebox.showwarning(
                "Credentials Missing",
                "Could not read config/secrets.py. Please set credentials before running.",
            )
            return False

        needs_linkedin = "linkedin" in selected_platform or selected_platform == "all"
        needs_naukri = "naukri" in selected_platform or selected_platform == "all"

        missing = []
        if needs_linkedin:
            if self._is_placeholder_credential(secrets.get("username", "")):
                missing.append("LinkedIn username")
            if self._is_placeholder_credential(secrets.get("password", "")):
                missing.append("LinkedIn password")
        if needs_naukri:
            if self._is_placeholder_credential(secrets.get("naukri_username", "")):
                missing.append("Naukri username")
            if self._is_placeholder_credential(secrets.get("naukri_password", "")):
                missing.append("Naukri password")

        if missing:
            messagebox.showwarning(
                "Credentials Required",
                "Set valid credentials in config/secrets.py before run:\n- " + "\n- ".join(missing),
            )
            return False
        return True

    def _build_ui(self) -> None:
        top = ttk.Frame(self, padding=10)
        top.pack(fill="x")

        ttk.Button(top, text="Run Bot", command=self.start_run_all).pack(side="left", padx=(0, 8))
        ttk.Button(top, text="Stop Run", command=self.stop_run).pack(side="left", padx=(0, 8))
        self.referral_toggle_button = ttk.Button(top, text="Start Referrals", command=self.toggle_referrals)
        self.referral_toggle_button.pack(side="left", padx=(0, 8))
        ttk.Button(top, text="Refresh Reports", command=self.refresh_reports_and_logs).pack(side="left", padx=(0, 8))

        ttk.Label(top, text="Mode:").pack(side="left", padx=(16, 4))
        platform_modes = list(self.platform_mode_map.keys())
        mode_picker = ttk.Combobox(
            top,
            values=platform_modes,
            textvariable=self.platform_mode_var,
            state="readonly",
            width=32,
        )
        mode_picker.pack(side="left")

        ttk.Label(top, text="Status:").pack(side="left", padx=(16, 4))
        ttk.Label(top, textvariable=self.status_var).pack(side="left")

        ttk.Label(top, text="Last Run:").pack(side="left", padx=(16, 4))
        ttk.Label(top, textvariable=self.last_run_var).pack(side="left")
        ttk.Label(top, textvariable=self.referral_mode_var).pack(side="left", padx=(16, 4))

        summary = ttk.Frame(self, padding=(10, 0, 10, 10))
        summary.pack(fill="x")
        ttk.Label(summary, text="Applied:", font=("Helvetica", 11, "bold")).pack(side="left", padx=(0, 4))
        ttk.Label(summary, textvariable=self.applied_count_var).pack(side="left", padx=(0, 16))
        ttk.Label(summary, text="Failed:", font=("Helvetica", 11, "bold")).pack(side="left", padx=(0, 4))
        ttk.Label(summary, textvariable=self.failed_count_var).pack(side="left", padx=(0, 16))
        ttk.Label(summary, text="Naukri:", font=("Helvetica", 11, "bold")).pack(side="left", padx=(0, 4))
        ttk.Label(summary, textvariable=self.naukri_count_var).pack(side="left", padx=(0, 16))
        ttk.Label(summary, text="Internet:", font=("Helvetica", 11, "bold")).pack(side="left", padx=(0, 4))
        ttk.Label(summary, textvariable=self.internet_count_var).pack(side="left", padx=(0, 16))
        ttk.Label(summary, text="Referrals:", font=("Helvetica", 11, "bold")).pack(side="left", padx=(0, 4))
        ttk.Label(summary, textvariable=self.referral_count_var).pack(side="left", padx=(0, 16))

        notebook = ttk.Notebook(self)
        notebook.pack(fill="both", expand=True, padx=10, pady=(0, 10))

        self.tables["applied"] = self._create_table_tab(notebook, "Applied Report")
        self.tables["failed"] = self._create_table_tab(notebook, "Failed Report")
        self.tables["naukri"] = self._create_table_tab(notebook, "Naukri Report")
        self.tables["internet"] = self._create_table_tab(notebook, "Internet Report")
        self.tables["referrals"] = self._create_table_tab(notebook, "Referrals Report")

        logs_tab = ttk.Frame(notebook)
        notebook.add(logs_tab, text="Logs")

        self.log_text = tk.Text(logs_tab, wrap="word", font=("Menlo", 11))
        self.log_text.pack(side="left", fill="both", expand=True)

        yscroll = ttk.Scrollbar(logs_tab, orient="vertical", command=self.log_text.yview)
        yscroll.pack(side="right", fill="y")
        self.log_text.configure(yscrollcommand=yscroll.set, state="disabled")

        footer = ttk.Frame(self, padding=(10, 0, 10, 10))
        footer.pack(fill="x")
        ttk.Label(footer, text=CREDIT_TEXT).pack(side="right")

    def _create_table_tab(self, notebook: ttk.Notebook, title: str) -> ttk.Treeview:
        frame = ttk.Frame(notebook)
        notebook.add(frame, text=title)

        tree = ttk.Treeview(frame, show="headings")
        yscroll = ttk.Scrollbar(frame, orient="vertical", command=tree.yview)
        xscroll = ttk.Scrollbar(frame, orient="horizontal", command=tree.xview)
        tree.configure(yscrollcommand=yscroll.set, xscrollcommand=xscroll.set)

        tree.pack(side="top", fill="both", expand=True)
        xscroll.pack(side="bottom", fill="x")
        yscroll.pack(side="right", fill="y")
        return tree

    def _read_csv_tail(self, file_path: Path, limit: int = MAX_TABLE_ROWS) -> tuple[list[str], list[list[str]], int]:
        if not file_path.exists():
            return [], [], 0

        try:
            with open(file_path, "r", encoding="utf-8", errors="replace", newline="") as f:
                reader = csv.DictReader(f)
                headers = reader.fieldnames or []
                rows_tail: deque[list[str]] = deque(maxlen=limit)
                total_rows = 0
                for row in reader:
                    total_rows += 1
                    rows_tail.append([str(row.get(col, "")) for col in headers])
                return headers, list(rows_tail), total_rows
        except Exception:
            return [], [], 0

    def _read_report_cached(self, report_key: str, file_path: Path) -> tuple[list[str], list[list[str]], int, bool]:
        cache = self._report_cache.get(report_key)
        mtime = file_path.stat().st_mtime_ns if file_path.exists() else -1
        if cache and cache.get("mtime") == mtime:
            return cache["headers"], cache["rows"], cache["total"], False

        headers, rows, total = self._read_csv_tail(file_path)
        self._report_cache[report_key] = {
            "mtime": mtime,
            "headers": headers,
            "rows": rows,
            "total": total,
        }
        return headers, rows, total, True

    def _populate_tree(self, tree: ttk.Treeview, headers: list[str], rows: list[list[str]]) -> None:
        tree.delete(*tree.get_children())
        if not headers:
            tree["columns"] = ("Info",)
            tree.heading("Info", text="Info")
            tree.column("Info", width=1000, stretch=True, anchor="w")
            tree.insert("", "end", values=("No report data available yet.",))
            return

        tree["columns"] = headers
        for header in headers:
            tree.heading(header, text=header)
            tree.column(header, width=200, stretch=True, anchor="w")

        for row in reversed(rows):
            tree.insert("", "end", values=row)

    def _read_log_tail(self, limit: int = MAX_LOG_LINES) -> str:
        if not LOG_PATH.exists():
            return "No logs found yet."
        try:
            with open(LOG_PATH, "r", encoding="utf-8", errors="replace") as f:
                tail = deque(f, maxlen=limit)
            return "".join(tail) if tail else "Log file is empty."
        except Exception as e:
            return f"Unable to read logs: {e}"

    def _read_log_tail_cached(self) -> tuple[str, bool]:
        mtime = LOG_PATH.stat().st_mtime_ns if LOG_PATH.exists() else -1
        if self._log_cache.get("mtime") == mtime:
            return self._log_cache.get("text", ""), False
        text = self._read_log_tail()
        self._log_cache = {"mtime": mtime, "text": text}
        return text, True

    def _set_log_text(self, text: str) -> None:
        if self.log_text is None:
            return
        self.log_text.configure(state="normal")
        self.log_text.delete("1.0", "end")
        self.log_text.insert("end", text)
        self.log_text.see("end")
        self.log_text.configure(state="disabled")

    def _append_log_text(self, line: str) -> None:
        if self.log_text is None:
            return
        self.log_text.configure(state="normal")
        self.log_text.insert("end", line + "\n")
        self.log_text.see("end")
        self.log_text.configure(state="disabled")

    def refresh_reports_and_logs(self) -> None:
        applied_headers, applied_rows, applied_total, applied_changed = self._read_report_cached("applied", REPORT_FILES["applied"])
        failed_headers, failed_rows, failed_total, failed_changed = self._read_report_cached("failed", REPORT_FILES["failed"])
        naukri_headers, naukri_rows, naukri_total, naukri_changed = self._read_report_cached("naukri", REPORT_FILES["naukri"])
        internet_headers, internet_rows, internet_total, internet_changed = self._read_report_cached("internet", REPORT_FILES["internet"])
        referral_headers, referral_rows, referral_total, referral_changed = self._read_report_cached("referrals", REPORT_FILES["referrals"])

        if applied_changed:
            self._populate_tree(self.tables["applied"], applied_headers, applied_rows)
        if failed_changed:
            self._populate_tree(self.tables["failed"], failed_headers, failed_rows)
        if naukri_changed:
            self._populate_tree(self.tables["naukri"], naukri_headers, naukri_rows)
        if internet_changed:
            self._populate_tree(self.tables["internet"], internet_headers, internet_rows)
        if referral_changed:
            self._populate_tree(self.tables["referrals"], referral_headers, referral_rows)

        self.applied_count_var.set(str(applied_total))
        self.failed_count_var.set(str(failed_total))
        self.naukri_count_var.set(str(naukri_total))
        self.internet_count_var.set(str(internet_total))
        self.referral_count_var.set(str(referral_total))

        logs_text, logs_changed = self._read_log_tail_cached()
        if logs_changed:
            self._set_log_text(logs_text)

    def start_run_all(self) -> None:
        if self.process and self.process.poll() is None:
            messagebox.showinfo("Already Running", "A bot run is already in progress.")
            return

        env = os.environ.copy()
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        env["AUTO_START_REFERRALS"] = "1" if self.referrals_for_next_run else "0"

        selected_mode = self.platform_mode_var.get().strip()
        selected_platform = self.platform_mode_map.get(selected_mode, None)
        if not self._validate_credentials_for_mode(selected_platform):
            self.status_var.set("Blocked: credentials missing")
            return

        if selected_platform:
            env["AUTO_PLATFORM_CHOICE"] = selected_platform
        else:
            env.pop("AUTO_PLATFORM_CHOICE", None)

        command = [sys.executable, "runAiBot.py"]
        try:
            self.process = subprocess.Popen(
                command,
                cwd=str(ROOT_DIR),
                env=env,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1,
            )
        except Exception as e:
            messagebox.showerror("Run Failed", f"Unable to start bot:\n{e}")
            self.status_var.set("Start failed")
            return

        self.status_var.set("Running")
        self.last_run_var.set("Running now")
        self._append_log_text(f"[dashboard] Started runAiBot.py with mode: {selected_mode}")
        self._append_log_text(f"[dashboard] Referral mode for this run: {'ON' if self.referrals_for_next_run else 'OFF'}")
        self._append_log_text(f"[dashboard] {CREDIT_TEXT}")

        self.reader_thread = threading.Thread(target=self._read_process_output, daemon=True)
        self.reader_thread.start()

    def stop_run(self) -> None:
        if not self.process or self.process.poll() is not None:
            self.status_var.set("Idle")
            return

        try:
            self.process.terminate()
            self.status_var.set("Stopping...")
            self._append_log_text("[dashboard] Stop requested.")
        except Exception as e:
            messagebox.showerror("Stop Failed", f"Unable to stop process:\n{e}")

    def toggle_referrals(self) -> None:
        self.referrals_for_next_run = not self.referrals_for_next_run
        if self.referrals_for_next_run:
            self.referral_mode_var.set("Referrals: ON")
            if self.referral_toggle_button:
                self.referral_toggle_button.configure(text="Stop Referrals")
            self._append_log_text("[dashboard] Referrals enabled for next run.")
        else:
            self.referral_mode_var.set("Referrals: OFF")
            if self.referral_toggle_button:
                self.referral_toggle_button.configure(text="Start Referrals")
            self._append_log_text("[dashboard] Referrals disabled for next run.")

    def _read_process_output(self) -> None:
        if not self.process or not self.process.stdout:
            return
        for line in self.process.stdout:
            cleaned = line.rstrip("\n")
            if cleaned:
                self.output_queue.put(cleaned)

    def _poll_process_output(self) -> None:
        updated = False
        while True:
            try:
                line = self.output_queue.get_nowait()
            except queue.Empty:
                break
            updated = True
            self._append_log_text(line)

        if self.process and self.process.poll() is not None:
            exit_code = self.process.returncode
            status = "Completed" if exit_code == 0 else f"Exited ({exit_code})"
            self.status_var.set(status)
            self.last_run_var.set("Finished")
            self.process = None
            updated = True

        if updated:
            self.refresh_reports_and_logs()

        self.after(POLL_INTERVAL_MS, self._poll_process_output)

    def _periodic_refresh(self) -> None:
        # Keep reports and logs fresh continuously while applying.
        self.refresh_reports_and_logs()
        self.after(REFRESH_INTERVAL_MS, self._periodic_refresh)

    def _on_close(self) -> None:
        if self.process and self.process.poll() is None:
            should_close = messagebox.askyesno(
                "Exit Dashboard",
                "Bot is still running. Stop process and close dashboard?",
            )
            if not should_close:
                return
            try:
                self.process.terminate()
            except Exception:
                pass
        self.destroy()


if __name__ == "__main__":
    app = AutoApplyDashboard()
    app.mainloop()
