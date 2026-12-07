"""Entry point: run python main.py or double-click Start_Smart_Campus_Console.bat."""

from ui.console_ui import main


if __name__ == "__main__":
    try:
        main()
    except (EOFError, KeyboardInterrupt):
        print("\nSession ended. Goodbye!")
