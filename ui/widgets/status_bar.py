"""Show the current desktop operation and its status."""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk


class StatusBar(ttk.Frame):
    def __init__(self, master: tk.Misc):
        super().__init__(master)
        self.status_var = tk.StringVar(value="not started")
        self.command_var = tk.StringVar(value="")

        ttk.Label(self, text="Status:").grid(row=0, column=0, padx=(0, 6), sticky="w")
        ttk.Label(self, textvariable=self.status_var).grid(row=0, column=1, padx=(0, 18), sticky="w")
        ttk.Label(self, textvariable=self.command_var).grid(row=0, column=2, sticky="ew")

        self.columnconfigure(2, weight=1)

    def set_status(self, value: str) -> None:
        self.status_var.set(value)

    def set_command(self, value: str) -> None:
        self.command_var.set(value)
