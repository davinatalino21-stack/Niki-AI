import ctypes
import sys
from pathlib import Path

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from config import APP_NAME
from interface.main_window import MainWindow

ICON_PATH = Path(__file__).resolve().parent / "assets" / "niki_icon.svg"


def set_windows_app_identity() -> None:
    """Give Windows a distinct taskbar identity instead of the Python icon."""
    if sys.platform == "win32":
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
                "Niki.AI.Desktop"
            )
        except (AttributeError, OSError):
            pass


def main() -> int:
    set_windows_app_identity()

    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)

    app_icon = QIcon(str(ICON_PATH))
    if not app_icon.isNull():
        app.setWindowIcon(app_icon)

    window = MainWindow()
    if not app_icon.isNull():
        window.setWindowIcon(app_icon)
    window.show()

    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
