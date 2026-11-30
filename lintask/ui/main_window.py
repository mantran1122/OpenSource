"""Main Window hosting tabs, background worker threads, shortcuts, and System Tray integration."""
import os
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QIcon, QKeySequence, QShortcut
from PyQt6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QSystemTrayIcon, QApplication, QLabel
from qfluentwidgets import (
    FluentWindow,
    FluentIcon,
    NavigationItemPosition,
    NavigationWidget,
    RoundMenu,
    Action,
    CaptionLabel,
)

from .theme import theme_manager
from .tabs.performance_tab import PerformanceTab
from .tabs.processes_tab import ProcessesTab
from .tabs.startup_tab import StartupTab
from .tabs.services_tab import ServicesTab
from .tabs.settings_tab import SettingsTab
from ..core.collector import MetricsCollector


class _MiniStatusWidget(NavigationWidget):
    """Compact live CPU/RAM footer badge inside the navigation sidebar."""

    def __init__(self, parent=None):
        super().__init__(isSelectable=False, parent=parent)
        self._cpu_pct = 0.0
        self._mem_pct = 0.0
        self._has_data = False

        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 2, 4, 2)
        layout.setSpacing(0)

        self.label = CaptionLabel("--%")
        self.label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        layout.addWidget(self.label)
        self.setFixedSize(40, 36)
        self.apply_theme()

    def setCompacted(self, isCompacted: bool):
        self.isCompacted = isCompacted
        if isCompacted:
            self.setFixedSize(40, 36)
        else:
            self.setFixedSize(192, 36)
        self._refresh_text()

    def apply_theme(self):
        p = theme_manager.palette()
        self.label.setStyleSheet(
            f"color: {p.text_secondary}; background-color: {p.bg_surface_elevated}; "
            f"border: 1px solid {p.border_subtle}; border-radius: 6px; padding: 3px 4px; font-size: 10px;"
        )

    def _refresh_text(self):
        if not self._has_data:
            self.label.setText("--%" if self.isCompacted else "CPU --%  •  RAM --%")
            return
        if self.isCompacted:
            self.label.setText(f"{self._cpu_pct:.0f}%")
        else:
            self.label.setText(f"CPU {self._cpu_pct:.0f}%  •  RAM {self._mem_pct:.0f}%")

    def update_metrics(self, cpu_pct: float, mem_pct: float):
        self._cpu_pct = cpu_pct
        self._mem_pct = mem_pct
        self._has_data = True
        self._refresh_text()


class MainWindow(FluentWindow):
    """Main Application Window for LinTask Manager based on Windows 11 Fluent Design."""

    def __init__(self):
        super().__init__()
        self.setWindowTitle("LinTask Manager")
        self.resize(1180, 780)
        self.setMinimumSize(920, 620)

        # Apply persisted theme & accent color
        theme_manager.apply_initial_theme()
        settings = theme_manager.settings

        # Restore persisted window geometry if available
        geom = settings.window_geometry
        if geom is not None:
            try:
                self.restoreGeometry(geom)
            except Exception:
                pass

        # Set Window Icon
        root_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        self.icon_path = os.path.join(root_dir, "assets", "icons", "lintask.svg")
        if os.path.exists(self.icon_path):
            self.setWindowIcon(QIcon(self.icon_path))

        # Refine Navigation Sidebar width
        self.navigationInterface.setExpandWidth(210)

        # Initialize background collector thread with persisted interval
        self.collector = MetricsCollector(interval_sec=settings.update_interval)

        # 1. Performance Tab (Primary)
        self.performance_tab = PerformanceTab(self)
        self.performance_tab.setObjectName("performanceTab")
        self.addSubInterface(
            self.performance_tab,
            FluentIcon.SPEED_HIGH,
            "Performance",
            position=NavigationItemPosition.TOP,
        )

        # 2. Processes Tab
        self.processes_tab = ProcessesTab(process_mgr=self.collector.process_mgr, parent=self)
        self.processes_tab.setObjectName("processesTab")
        self.addSubInterface(
            self.processes_tab,
            FluentIcon.APPLICATION,
            "Processes",
            position=NavigationItemPosition.TOP,
        )

        # 3. Startup Apps Tab
        self.startup_tab = StartupTab(self)
        self.startup_tab.setObjectName("startupTab")
        self.addSubInterface(
            self.startup_tab,
            FluentIcon.POWER_BUTTON,
            "Startup Apps",
            position=NavigationItemPosition.TOP,
        )

        # 4. Services Tab
        self.services_tab = ServicesTab(self)
        self.services_tab.setObjectName("servicesTab")
        self.addSubInterface(
            self.services_tab,
            FluentIcon.SYNC,
            "Services",
            position=NavigationItemPosition.TOP,
        )

        # Live mini status widget above Settings
        self.mini_status = _MiniStatusWidget(self)
        self.navigationInterface.addWidget(
            routeKey="miniStatus",
            widget=self.mini_status,
            onClick=lambda: self.switchTo(self.performance_tab),
            position=NavigationItemPosition.BOTTOM,
            tooltip="Live CPU & RAM",
        )

        # 5. Settings Tab (Pinned to bottom)
        self.settings_tab = SettingsTab(main_window=self, parent=self)
        self.settings_tab.setObjectName("settingsTab")
        self.addSubInterface(
            self.settings_tab,
            FluentIcon.SETTING,
            "Settings",
            position=NavigationItemPosition.BOTTOM,
        )

        # System Tray Configuration
        self.minimize_to_tray = settings.minimize_to_tray
        self._tray_notification_shown = False
        self._setup_tray(self.icon_path)

        # Keyboard Shortcuts
        self._setup_shortcuts()

        # Connect signals
        theme_manager.theme_changed.connect(self._on_theme_changed)
        self.collector.snapshot_ready.connect(self.performance_tab.update_snapshot)
        self.collector.snapshot_ready.connect(self._update_tray_tooltip)
        self.collector.snapshot_ready.connect(
            lambda snap: self.mini_status.update_metrics(snap.cpu.overall_percent, snap.memory.percent)
        )
        self.collector.processes_ready.connect(self.processes_tab.update_processes)
        self.collector.start()

    def _on_theme_changed(self):
        self.mini_status.apply_theme()

    def _setup_shortcuts(self):
        """Register global keyboard shortcuts for fast navigation and search."""
        tabs = [
            self.performance_tab,
            self.processes_tab,
            self.startup_tab,
            self.services_tab,
            self.settings_tab,
        ]
        for idx, tab in enumerate(tabs, start=1):
            sc = QShortcut(QKeySequence(f"Ctrl+{idx}"), self)
            sc.activated.connect(lambda t=tab: self.switchTo(t))

        sc_search = QShortcut(QKeySequence("Ctrl+F"), self)
        sc_search.activated.connect(self._focus_current_search)

        sc_refresh = QShortcut(QKeySequence("F5"), self)
        sc_refresh.activated.connect(self._refresh_current_tab)

    def _focus_current_search(self):
        current = self.stackedWidget.currentWidget()
        if hasattr(current, "search_input"):
            current.search_input.setFocus()
            current.search_input.selectAll()

    def _refresh_current_tab(self):
        current = self.stackedWidget.currentWidget()
        if hasattr(current, "reload_items"):
            current.reload_items()
        elif hasattr(current, "reload_services"):
            current.reload_services()

    def _setup_tray(self, icon_path: str):
        """Configure System Tray Icon on Linux panel/taskbar."""
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return

        self.tray_icon = QSystemTrayIcon(self)
        if os.path.exists(icon_path):
            self.tray_icon.setIcon(QIcon(icon_path))
        self.tray_icon.setToolTip("LinTask Manager\nCPU: --% | RAM: --%")

        tray_menu = RoundMenu(parent=self)

        act_open = Action(FluentIcon.APPLICATION, "Open LinTask Manager", self)
        act_open.triggered.connect(self._show_and_activate)
        tray_menu.addAction(act_open)

        act_perf = Action(FluentIcon.SPEED_HIGH, "Performance", self)
        act_perf.triggered.connect(lambda: self._switch_and_show(self.performance_tab))
        tray_menu.addAction(act_perf)

        act_proc = Action(FluentIcon.APPLICATION, "Processes", self)
        act_proc.triggered.connect(lambda: self._switch_and_show(self.processes_tab))
        tray_menu.addAction(act_proc)

        tray_menu.addSeparator()

        act_exit = Action(FluentIcon.CLOSE, "Exit LinTask", self)
        act_exit.triggered.connect(self._force_quit)
        tray_menu.addAction(act_exit)

        self.tray_icon.setContextMenu(tray_menu)
        self.tray_icon.activated.connect(self._on_tray_activated)
        self.tray_icon.show()

    def _on_tray_activated(self, reason):
        """Clicking the tray icon toggles between showing and hiding the window."""
        if reason in (QSystemTrayIcon.ActivationReason.Trigger, QSystemTrayIcon.ActivationReason.DoubleClick):
            if self.isVisible() and not self.isMinimized():
                self.hide()
            else:
                self._show_and_activate()

    def _show_and_activate(self):
        """Restore window and bring it to foreground."""
        self.show()
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def _switch_and_show(self, interface):
        """Switch to specified tab and activate window."""
        self.switchTo(interface)
        self._show_and_activate()

    def _update_tray_tooltip(self, snapshot):
        """Update live system metrics in tray tooltip."""
        if hasattr(self, "tray_icon") and self.tray_icon.isVisible():
            cpu_p = snapshot.cpu.overall_percent
            mem_p = snapshot.memory.percent
            self.tray_icon.setToolTip(
                f"LinTask Manager\nCPU: {cpu_p:.1f}%\nRAM: {mem_p:.1f}%\nClick to open"
            )

    def _force_quit(self):
        """Explicitly quit application and terminate worker threads."""
        theme_manager.settings.window_geometry = self.saveGeometry()
        self.minimize_to_tray = False
        if hasattr(self, "collector"):
            self.collector.stop()
        if hasattr(self, "tray_icon"):
            self.tray_icon.hide()
        QApplication.quit()

    def closeEvent(self, event):
        """Minimize to system tray when closed, or quit if tray not active."""
        theme_manager.settings.window_geometry = self.saveGeometry()
        if getattr(self, "minimize_to_tray", False) and hasattr(self, "tray_icon") and self.tray_icon.isVisible():
            event.ignore()
            self.hide()
            if not self._tray_notification_shown:
                self.tray_icon.showMessage(
                    "LinTask Manager",
                    "LinTask is still monitoring in the background.\nClick the tray icon to restore.",
                    QSystemTrayIcon.MessageIcon.Information,
                    2500,
                )
                self._tray_notification_shown = True
        else:
            self._force_quit()
            super().closeEvent(event)
