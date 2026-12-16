"""Manage topic selection and actions in the desktop interface."""

from __future__ import annotations

import tkinter as tk
from tkinter import messagebox, ttk

from ui.core import command_builder as commands


class TopicPanel(ttk.LabelFrame):
    def __init__(self, master: tk.Misc, topic_var: tk.StringVar, run_command):
        super().__init__(master, text="Topics")
        self.topic_var = topic_var
        self.run_command = run_command

        ttk.Label(self, text="Topic").grid(row=0, column=0, sticky="w", padx=8, pady=(8, 4))
        ttk.Entry(self, textvariable=self.topic_var).grid(row=1, column=0, columnspan=5, sticky="ew", padx=8)

        self.add_button("Init", 2, 0, lambda: commands.topic_init(self.topic_var.get()))
        ttk.Button(self, text="Delete", command=self.delete_topic).grid(
            row=2,
            column=1,
            sticky="ew",
            padx=4,
            pady=8,
        )
        self.add_button("List", 2, 2, commands.topic_list)
        self.add_button("Status", 2, 3, lambda: commands.topic_status(self.topic_var.get()))
        self.add_button("Health", 2, 4, lambda: commands.topic_health(self.topic_var.get()))

        self.columnconfigure(0, weight=1)

    def add_button(self, text: str, row: int, column: int, factory) -> None:
        ttk.Button(self, text=text, command=lambda: self.run_command(factory())).grid(
            row=row,
            column=column,
            sticky="ew",
            padx=4,
            pady=8,
        )

    def delete_topic(self) -> None:
        topic = self.topic_var.get().strip()
        if not topic:
            messagebox.showinfo("ToYouGen Admin", "Topic is required.")
            return

        if messagebox.askyesno(
            "Confirm topic delete",
            f"Delete topic '{topic}' including data and output?",
        ):
            self.run_command(commands.topic_delete(topic))
