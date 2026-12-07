"""Tkinter utility for exercising NEAt's school and account managers.

This module deliberately contains no work at import time.  Run it directly
from the project directory with ``python debugging_manager_GUI.py``.
"""

from __future__ import annotations

import sqlite3
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, ttk
from typing import Callable, Optional

import schools_management as sch


PROJECT_ROOT = Path(__file__).resolve().parent


class DebugService:
    """Application-facing wrapper around the existing NEAt managers."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.data_dir = root / "data"
        self.db_manager = sch.dbmgr()
        self.db_manager.start()

    def close(self) -> None:
        self.db_manager.close_table()

    def add_school(
        self,
        admin_email: str,
        student_key: str,
        staff_key: str,
        school_name: str,
    ) -> int:
        self._require_values(
            ("admin email", admin_email),
            ("student key", student_key),
            ("staff key", staff_key),
            ("school name", school_name),
        )
        self.db_manager.add_sch(admin_email, student_key, staff_key, school_name)
        school_id = self.db_manager.get_sch_id(school_name)  #Performs a check to see if the school was created.
        if not school_id: #Uses code references from main.py to check action was performed.
            raise RuntimeError("The school was created but could not be found afterwards.")
            #That RuntimeError should never occur.
        return int(school_id[0])

    def school_details(self, school_name: str) -> tuple[int, str, str]:
        self._require_values(("school name", school_name))
        school_id = self.db_manager.get_sch_id(school_name)
        staff_key = self.db_manager.get_staff_key(school_name)
        student_key = self.db_manager.get_student_key(school_name)
        if not school_id:
            raise LookupError(f"No school named {school_name!r} was found.")
        if staff_key is None or student_key is None:
            raise RuntimeError(f"School {school_name!r} has incomplete registration keys.")
        school_path = self.data_dir / "schools" / str(school_id[0])
        decrypted_staff_key = self.db_manager.hash_(
            True,
            staff_key[0],
            school_path / "safetheehee.michael_jackson",
        )
        if isinstance(decrypted_staff_key, bytes):
            decrypted_staff_key = decrypted_staff_key.decode("utf-8")
        return int(school_id[0]), str(decrypted_staff_key), str(student_key[0])

    def add_account(
        self,
        school_name: str,
        username: str,
        password: str,
        account_type: str,
        staff_level: int,
        registration_key: str,
    ) -> None:
        self._require_values(
            ("school name", school_name),
            ("username", username),
            ("password", password),
            ("registration key", registration_key),
        )
        school_id, _, _ = self.school_details(school_name)
        account_manager = sch.accmgr(school_name, school_id)
        if account_type == "Teacher":
            created = account_manager.add_teacher(
                username, password, staff_level, registration_key
            )
        else:
            created = account_manager.add_student(
                username, password, str(staff_level), registration_key
            )
        if not created:
            raise PermissionError(
                "The registration key was rejected. Check the school and key, then try again."
            )

    @staticmethod
    def _require_values(*values: tuple[str, str]) -> None:
        missing = [label for label, value in values if not value.strip()]
        if missing:
            raise ValueError("Enter: " + ", ".join(missing) + ".")


class FieldFrame(ttk.LabelFrame):
    """Small reusable labelled-entry form."""

    def __init__(self, parent: tk.Misc, title: str) -> None:
        super().__init__(parent, text=title, padding=12)
        self.columnconfigure(1, weight=1)
        self.entries: dict[str, ttk.Entry] = {}

    def add_entry(
        self,
        key: str,
        label: str,
        row: int,
        *,
        show: Optional[str] = None,
        width: int = 36,
    ) -> ttk.Entry:
        ttk.Label(self, text=label).grid(row=row, column=0, sticky="w", padx=(0, 10), pady=4)
        entry = ttk.Entry(self, width=width, show=show)
        entry.grid(row=row, column=1, sticky="ew", pady=4)
        self.entries[key] = entry
        return entry

    def value(self, key: str) -> str:
        return self.entries[key].get().strip()

    def clear(self) -> None:
        for entry in self.entries.values():
            entry.delete(0, tk.END)


class SchoolPanel(ttk.Frame):
    def __init__(self, parent: tk.Misc, service: DebugService, report: Callable[[str], None]) -> None:
        super().__init__(parent, padding=16)
        self.service = service
        self.report = report
        self.form = FieldFrame(self, "Register school")
        self.form.pack(fill="x")
        self.form.add_entry("admin_email", "Administrator email", 0)
        self.form.add_entry("student_key", "Student registration key", 1)
        self.form.add_entry("staff_key", "Staff registration key", 2)
        self.form.add_entry("school_name", "School name", 3)
        buttons = ttk.Frame(self)
        buttons.pack(fill="x", pady=(12, 0))
        ttk.Button(buttons, text="Register school", command=self.register).pack(side="left")
        ttk.Button(buttons, text="Clear", command=self.form.clear).pack(side="left", padx=8)

    def register(self) -> None:
        try:
            school_id = self.service.add_school(
                self.form.value("admin_email"),
                self.form.value("student_key"),
                self.form.value("staff_key"),
                self.form.value("school_name"),
            )
        except (OSError, sqlite3.Error, ValueError, RuntimeError) as error:
            self.report_error(error)
            return
        self.report(f"School registered successfully. Internal id: {school_id}")
        messagebox.showinfo("School registered", f"School created with internal id {school_id}.")
        self.form.clear()

    def report_error(self, error: Exception) -> None:
        self.report(f"School registration failed: {error}")
        messagebox.showerror("School registration failed", str(error))


class LookupPanel(ttk.Frame):
    def __init__(self, parent: tk.Misc, service: DebugService, report: Callable[[str], None]) -> None:
        super().__init__(parent, padding=16)
        self.service = service
        self.report = report
        self.form = FieldFrame(self, "School information")
        self.form.pack(fill="x")
        self.form.add_entry("school_name", "School name", 0)
        ttk.Button(self, text="Look up school", command=self.lookup).pack(anchor="w", pady=(12, 8))
        self.result = tk.Text(self, height=7, width=70, state="disabled", wrap="word")
        self.result.pack(fill="both", expand=True)

    def lookup(self) -> None:
        try:
            school_id, staff_key, student_key = self.service.school_details(
                self.form.value("school_name")
            )
        except (sqlite3.Error, ValueError, LookupError) as error:
            self.report(f"Lookup failed: {error}")
            messagebox.showerror("Lookup failed", str(error))
            return
        details = (
            f"School: {self.form.value('school_name')}\n"
            f"Internal id: {school_id}\n"
            f"Staff registration key: {staff_key}\n"
            f"Student registration key: {student_key}"
        )
        self.result.configure(state="normal")
        self.result.delete("1.0", tk.END)
        self.result.insert("1.0", details)
        self.result.configure(state="disabled")
        self.report(f"School lookup completed for id {school_id}.")


class AccountPanel(ttk.Frame):
    def __init__(self, parent: tk.Misc, service: DebugService, report: Callable[[str], None]) -> None:
        super().__init__(parent, padding=16)
        self.service = service
        self.report = report
        self.form = FieldFrame(self, "Create account")
        self.form.pack(fill="x")
        self.form.add_entry("school_name", "School name", 0)
        self.form.add_entry("username", "Username", 1)
        self.form.add_entry("password", "Password", 2, show="*")
        self.form.add_entry("registration_key", "Registration key", 3)
        ttk.Label(self.form, text="Account type").grid(row=4, column=0, sticky="w", padx=(0, 10), pady=4)
        self.account_type = ttk.Combobox(self.form, values=("Teacher", "Student"), state="readonly")
        self.account_type.current(0)
        self.account_type.grid(row=4, column=1, sticky="ew", pady=4)
        self.form.add_entry("staff_level", "Staff level (teachers)", 5)
        buttons = ttk.Frame(self)
        buttons.pack(fill="x", pady=(12, 0))
        ttk.Button(buttons, text="Create account", command=self.create_account).pack(side="left")
        ttk.Button(buttons, text="Clear", command=self.form.clear).pack(side="left", padx=8)

    def create_account(self) -> None:
        try:
            staff_level = int(self.form.value("staff_level") or "0")
            self.service.add_account(
                self.form.value("school_name"),
                self.form.value("username"),
                self.form.value("password"),
                self.account_type.get(),
                staff_level,
                self.form.value("registration_key"),
            )
        except (OSError, sqlite3.Error, ValueError, LookupError, PermissionError) as error:
            self.report(f"Account creation failed: {error}")
            messagebox.showerror("Account creation failed", str(error))
            return
        self.report(f"{self.account_type.get()} account {self.form.value('username')!r} created.")
        messagebox.showinfo("Account created", "The account was created successfully.")
        self.form.clear()


class DebuggerApp(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title("NEAt Debug Manager")
        self.geometry("720x620")
        self.minsize(620, 500)
        self.service = DebugService(PROJECT_ROOT)
        self.protocol("WM_DELETE_WINDOW", self.close)
        self._configure_style()
        self._build_ui()

    def _configure_style(self) -> None:
        style = ttk.Style(self)
        if "vista" in style.theme_names():
            style.theme_use("vista")

    def _build_ui(self) -> None:
        header = ttk.Frame(self, padding=(16, 16, 16, 8))
        header.pack(fill="x")
        ttk.Label(header, text="NEAt School Manager", font=("Segoe UI", 16, "bold")).pack(anchor="w")
        ttk.Label(
            header,
            text="Create test schools and accounts, and inspect stored registration keys.",
        ).pack(anchor="w", pady=(4, 0))

        notebook = ttk.Notebook(self)
        notebook.pack(fill="both", expand=True, padx=8)
        school_panel = SchoolPanel(notebook, self.service, self.report)
        notebook.add(school_panel, text="Schools")
        lookup_panel = LookupPanel(notebook, self.service, self.report)
        notebook.add(lookup_panel, text="Look up")
        account_panel = AccountPanel(notebook, self.service, self.report)
        notebook.add(account_panel, text="Accounts")

        log_frame = ttk.LabelFrame(self, text="Activity", padding=8)
        log_frame.pack(fill="x", padx=8, pady=8)
        self.log = tk.Text(log_frame, height=5, state="disabled", wrap="word")
        self.log.pack(fill="x")
        self.report("Ready.")

    def report(self, message: str) -> None:
        self.log.configure(state="normal")
        self.log.insert(tk.END, message + "\n")
        self.log.see(tk.END)
        self.log.configure(state="disabled")

    def close(self) -> None:
        self.service.close()
        self.destroy()


def main() -> None:
    app = DebuggerApp()
    app.mainloop()


if __name__ == "__main__":
    main()
