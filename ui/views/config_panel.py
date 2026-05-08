from __future__ import annotations

import tkinter as tk
from tkinter import messagebox, ttk

from ui.core import command_builder as commands


class ConfigPanel(ttk.LabelFrame):
    def __init__(self, master: tk.Misc, topic_var: tk.StringVar, run_command, show_message):
        super().__init__(master, text="Admin")
        self.topic_var = topic_var
        self.run_command = run_command
        self.show_message = show_message
        self.step_var = tk.StringVar(value=commands.STEPS[0])
        self.artifact_var = tk.StringVar()
        self.file_var = tk.StringVar(value="script.txt")

        ttk.Label(self, text="Step").grid(row=0, column=0, sticky="w", padx=8, pady=(8, 4))
        ttk.Combobox(
            self,
            textvariable=self.step_var,
            values=commands.STEPS,
            state="readonly",
        ).grid(row=1, column=0, columnspan=4, sticky="ew", padx=8)

        self.add_button("Clean Step", 2, 0, lambda: commands.clean_step(self.topic_var.get(), self.step_var.get()))
        ttk.Button(self, text="Clean All", command=self.clean_all).grid(row=2, column=1, sticky="ew", padx=4, pady=8)
        self.add_button("Lock Step", 2, 2, lambda: commands.lock_step(self.topic_var.get(), self.step_var.get()))
        self.add_button("Unlock Step", 2, 3, lambda: commands.unlock_step(self.topic_var.get(), self.step_var.get()))

        ttk.Label(self, text="Artifact").grid(row=3, column=0, sticky="w", padx=8, pady=(8, 4))
        ttk.Entry(self, textvariable=self.artifact_var).grid(row=4, column=0, columnspan=4, sticky="ew", padx=8)

        self.add_button(
            "Lock Artifact",
            5,
            0,
            lambda: commands.lock_artifact(self.topic_var.get(), self.artifact_var.get()),
        )
        self.add_button(
            "Unlock Artifact",
            5,
            1,
            lambda: commands.unlock_artifact(self.topic_var.get(), self.artifact_var.get()),
        )
        self.add_button("Show Locks", 5, 2, lambda: commands.show_locks(self.topic_var.get()))

        self.add_button("Show Config", 6, 0, lambda: commands.show_config(self.topic_var.get()))
        ttk.Button(self, text="Validate Config", command=self.validate_config_unavailable).grid(
            row=6,
            column=1,
            sticky="ew",
            padx=4,
            pady=8,
        )
        self.add_button("Update Step", 6, 2, lambda: commands.update_step(self.topic_var.get(), self.step_var.get()))

        ttk.Label(self, text="Update file").grid(row=7, column=0, sticky="w", padx=8, pady=(8, 4))
        ttk.Entry(self, textvariable=self.file_var).grid(row=8, column=0, columnspan=3, sticky="ew", padx=8)
        self.add_button("Update File", 8, 3, lambda: commands.update_file(self.topic_var.get(), self.file_var.get()))

        self.columnconfigure(0, weight=1)

    def add_button(self, text: str, row: int, column: int, factory) -> None:
        ttk.Button(self, text=text, command=lambda: self.run_command(factory())).grid(
            row=row,
            column=column,
            sticky="ew",
            padx=4,
            pady=8,
        )

    def clean_all(self) -> None:
        topic = self.topic_var.get().strip()
        if not topic:
            self.show_message("Topic is required.")
            return

        confirmed = messagebox.askyesno(
            "Confirm clean all",
            f"Clean all output for topic '{topic}'?",
        )
        if confirmed:
            self.run_command(commands.clean_all(topic))

    def validate_config_unavailable(self) -> None:
        self.show_message("Validate Config is not available because the CLI has no config validate command yet.")
