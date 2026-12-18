import logging
import sys
import traceback
from pathlib import Path

try:  # make screen coordinates exact on high-DPI displays (needed for number labels)
    import ctypes
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception:
    try:
        ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass

logging.basicConfig(filename=str(Path(__file__).parent / "assistant.log"), level=logging.INFO)


def main():
    try:
        from engine import Engine
        from gui import App
        App(Engine()).mainloop()
    except Exception:
        logging.error(traceback.format_exc())
        traceback.print_exc()
        input("The assistant crashed. Press Enter to close...")
        sys.exit(1)


if __name__ == "__main__":
    main()
