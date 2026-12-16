"""Connect desktop panels and dispatch user actions."""

from __future__ import annotations

import queue
import sys
import threading
import tkinter as tk
from tkinter import messagebox, ttk

from ui.core.command_builder import CliCommand
from ui.core.command_runner import CommandResult, run_cli_command
from ui.core.ui_state import STATUS_ERROR, STATUS_NOT_STARTED, STATUS_RUNNING, STATUS_SUCCESS, UiState
from ui.views.config_panel import ConfigPanel
from ui.views.logs_panel import LogsPanel
from ui.views.run_panel import RunPanel
from ui.views.topic_panel import TopicPanel
from ui.widgets.status_bar import StatusBar
from core.application.legacy_surface_policy import legacy_tk_notice


class MainWindow(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("ToYouGen Admin")
        self.geometry("1180x760")
        self.minsize(900, 600)

        self.state_model = UiState()
        self.topic_var = tk.StringVar()
        self.result_queue: queue.Queue[CommandResult | Exception] = queue.Queue()
        self.running = False

        self.content = ttk.Frame(self, padding=10)
        self.content.grid(row=0, column=0, sticky="nsew")
        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)

        self.left = ttk.Frame(self.content)
        self.left.grid(row=0, column=0, sticky="nsew", padx=(0, 10))
        self.logs_panel = LogsPanel(self.content)
        self.logs_panel.grid(row=0, column=1, sticky="nsew")
        self.status_bar = StatusBar(self.content)
        self.status_bar.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(8, 0))

        self.content.columnconfigure(0, weight=0)
        self.content.columnconfigure(1, weight=1)
        self.content.rowconfigure(0, weight=1)

        TopicPanel(self.left, self.topic_var, self.run_command).grid(row=0, column=0, sticky="ew", pady=(0, 8))
        RunPanel(self.left, self.topic_var, self.run_command).grid(row=1, column=0, sticky="ew", pady=(0, 8))
        ConfigPanel(self.left, self.topic_var, self.run_command, self.show_message).grid(
            row=2,
            column=0,
            sticky="ew",
        )

        self.left.columnconfigure(0, weight=1)
        self.set_status(STATUS_NOT_STARTED)
        self.logs_panel.set_text("Ready. All actions run through python -m cli.main ...")

    def run_command(self, command: CliCommand) -> None:
        if self.running:
            self.show_message("A command is already running.")
            return

        self.running = True
        self.set_status(STATUS_RUNNING)
        self.state_model.last_command = command.display
        self.status_bar.set_command(command.display)
        self.logs_panel.set_text(f"$ {command.display}\n\nRunning...\n")

        worker = threading.Thread(target=self._run_in_background, args=(command,), daemon=True)
        worker.start()
        self.after(100, self.poll_result)

    def _run_in_background(self, command: CliCommand) -> None:
        try:
            self.result_queue.put(run_cli_command(command))
        except Exception as exc:
            self.result_queue.put(exc)

    def poll_result(self) -> None:
        try:
            result = self.result_queue.get_nowait()
        except queue.Empty:
            self.after(100, self.poll_result)
            return

        self.running = False

        if isinstance(result, Exception):
            self.set_status(STATUS_ERROR)
            self.logs_panel.set_text(f"{type(result).__name__}: {result}")
            return

        self.set_status(STATUS_SUCCESS if result.success else STATUS_ERROR)
        self.status_bar.set_command(result.command)
        self.logs_panel.set_text(
            "\n".join(
                [
                    f"$ {result.command}",
                    f"returncode={result.returncode}",
                    "",
                    result.output or "(no output)",
                ]
            )
        )

    def set_status(self, value: str) -> None:
        self.state_model.status = value
        self.status_bar.set_status(value)

    def show_message(self, value: str) -> None:
        messagebox.showinfo("ToYouGen Admin", value)


def main() -> int:
    print(legacy_tk_notice().message, file=sys.stderr)
    app = MainWindow()
    app.mainloop()
    return 0
