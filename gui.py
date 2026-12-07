"""Desktop entry point: run python gui.py or double-click Start_Smart_Campus.bat."""

import tkinter as tk

from ui.gui import CampusApp


if __name__ == "__main__":
    window = tk.Tk()
    CampusApp(window)
    window.mainloop()
