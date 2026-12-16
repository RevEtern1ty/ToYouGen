"""Collect pipeline run options from the desktop interface."""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from ui.core import command_builder as commands


class RunPanel(ttk.LabelFrame):
    def __init__(self, master: tk.Misc, topic_var: tk.StringVar, run_command):
        super().__init__(master, text="Run")
        self.topic_var = topic_var
        self.run_command = run_command
        self.product_var = tk.StringVar(value=commands.DEFAULT_PRODUCT)

        ttk.Label(self, text="Product").grid(row=0, column=0, sticky="w", padx=8, pady=(8, 4))
        ttk.Combobox(
            self,
            textvariable=self.product_var,
            values=commands.PRODUCTS,
            state="readonly",
        ).grid(row=1, column=0, sticky="ew", padx=8)

        self.add_button("Run Mock", 2, 0, lambda: commands.run_mock(self.topic_var.get(), self.product_var.get()))
        self.add_button("Dry Run", 2, 1, lambda: commands.run_dry(self.topic_var.get(), self.product_var.get()))
        self.add_button(
            "Resume Auto",
            2,
            2,
            lambda: commands.run_resume_auto(self.topic_var.get(), self.product_var.get()),
        )

        ttk.Label(self, text="Real/prod mode is intentionally unavailable.").grid(
            row=3,
            column=0,
            columnspan=3,
            sticky="w",
            padx=8,
            pady=(0, 8),
        )

        self.columnconfigure(0, weight=1)

    def add_button(self, text: str, row: int, column: int, factory) -> None:
        ttk.Button(self, text=text, command=lambda: self.run_command(factory())).grid(
            row=row,
            column=column,
            sticky="ew",
            padx=4,
            pady=8,
        )
