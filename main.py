"""DayZHub - DayZ Standalone Launcher entry point."""

from __future__ import annotations

import sys

from PySide6.QtWidgets import QApplication

from dayzhub import APP_NAME
from dayzhub.services.updater import cleanup_leftover_update_files
from dayzhub.ui.main_window import MainWindow
from dayzhub.ui.theme import build_stylesheet, svg_icon


def main() -> int:
    cleanup_leftover_update_files()
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setWindowIcon(svg_icon("app_logo", 64))
    app.setStyleSheet(build_stylesheet())

    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
