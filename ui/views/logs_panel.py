"""Present command output in the desktop log panel."""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from ui.widgets.log_view import LogView


class LogsPanel(ttk.LabelFrame):
    def __init__(self, master: tk.Misc):
        super().__init__(master, text="Logs")
        self.log_view = LogView(self)
        self.log_view.grid(row=0, column=0, sticky="nsew", padx=8, pady=8)
        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)

    def set_text(self, value: str) -> None:
        self.log_view.set_text(value)

    def append(self, value: str) -> None:
        self.log_view.append(value)
