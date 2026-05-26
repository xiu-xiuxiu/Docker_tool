from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from docker_start import DockerStarterApp


def main() -> None:
    root = tk.Tk()
    style = ttk.Style(root)
    if "vista" in style.theme_names():
        style.theme_use("vista")
    DockerStarterApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()