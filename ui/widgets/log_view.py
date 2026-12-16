"""Display and update the scrollable command output."""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk


class LogView(ttk.Frame):
    def __init__(self, master: tk.Misc):
        super().__init__(master)

        self.text = tk.Text(self, wrap="word", height=24, state="disabled")
        scroll = ttk.Scrollbar(self, orient="vertical", command=self.text.yview)
        self.text.configure(yscrollcommand=scroll.set)

        self.text.grid(row=0, column=0, sticky="nsew")
        scroll.grid(row=0, column=1, sticky="ns")

        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)

    def set_text(self, value: str) -> None:
        self.text.configure(state="normal")
        self.text.delete("1.0", "end")
        self.text.insert("1.0", value)
        self.text.configure(state="disabled")
        self.text.see("end")

    def append(self, value: str) -> None:
        self.text.configure(state="normal")
        self.text.insert("end", value)
        self.text.configure(state="disabled")
        self.text.see("end")
