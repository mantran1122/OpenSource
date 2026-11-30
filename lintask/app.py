"""Application entrypoint helper."""
import sys
from PyQt6.QtWidgets import QApplication
from .ui.main_window import MainWindow
from .ui.theme import make_app_font
from .utils.desktop_integration import is_shortcut_installed, install_shortcut


def main():
    """Run LinTask Manager application."""
    app = QApplication(sys.argv)
    app.setApplicationName("LinTask Manager")
    app.setApplicationDisplayName("LinTask Manager")
    app.setOrganizationName("LinTask")
    
    # Associate running application with desktop file (omitting .desktop per Qt guideline)
    # This enables docks/taskbars to recognize the process and display its native icon.
    app.setDesktopFileName("lintask")

    # Auto-register desktop shortcut silently on first run if not already present
    if not is_shortcut_installed():
        install_shortcut()

    # Prevent quitting when window is minimized to system tray
    app.setQuitOnLastWindowClosed(False)

    # Set default clean system font with proper cross-distro fallback
    app.setFont(make_app_font())

    window = MainWindow()
    window.show()

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
