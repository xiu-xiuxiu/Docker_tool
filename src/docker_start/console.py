from __future__ import annotations

import ctypes
import os
import sys

from .constants import CONSOLE_TITLE


class ConsoleWriter:
    def __init__(self) -> None:
        self.kernel32 = ctypes.windll.kernel32
        self.owns_console = False
        self.stdout_handle: object | None = None
        self.stderr_handle: object | None = None
        self.original_stdout = sys.stdout
        self.original_stderr = sys.stderr

    def ensure_console(self) -> None:
        if os.name != "nt":
            return

        if self.kernel32.GetConsoleWindow() == 0:
            if self.kernel32.AllocConsole() == 0:
                return
            self.owns_console = True

        self.kernel32.SetConsoleTitleW(CONSOLE_TITLE)

        if self.stdout_handle is None:
            self.stdout_handle = open("CONOUT$", "w", encoding="utf-8", buffering=1)
            self.stderr_handle = open("CONOUT$", "w", encoding="utf-8", buffering=1)
            sys.stdout = self.stdout_handle
            sys.stderr = self.stderr_handle

    def minimize_console(self) -> None:
        if os.name != "nt":
            return

        console_window = self.kernel32.GetConsoleWindow()
        if console_window == 0 or not self.owns_console:
            return

        ctypes.windll.user32.ShowWindow(console_window, 6)

    def write_line(self, message: str) -> None:
        if not message:
            return

        self.ensure_console()
        if self.stdout_handle is None:
            return

        print(message, flush=True)

    def close(self) -> None:
        sys.stdout = self.original_stdout
        sys.stderr = self.original_stderr

        if self.stdout_handle is not None:
            self.stdout_handle.close()
            self.stdout_handle = None
        if self.stderr_handle is not None:
            self.stderr_handle.close()
            self.stderr_handle = None

        if self.owns_console and os.name == "nt":
            self.kernel32.FreeConsole()
            self.owns_console = False