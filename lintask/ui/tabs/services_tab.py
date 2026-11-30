"""Services Tab for listing, filtering, inspecting logs, and controlling systemd services asynchronously."""
import subprocess
from typing import List, Optional
from PyQt6.QtCore import Qt, QPoint, QThread, pyqtSignal, QRectF
from PyQt6.QtGui import QColor, QPainter
from PyQt6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QHeaderView,
    QApplication,
    QStyledItemDelegate,
)
from qfluentwidgets import (
    TitleLabel,
    CaptionLabel,
    SearchLineEdit,
    ComboBox,
    PrimaryPushButton,
    PushButton,
    TableView,
    CardWidget,
    PlainTextEdit,
    IndeterminateProgressRing,
    RoundMenu,
    Action,
    FluentIcon,
    InfoBar,
    InfoBarPosition,
)

from ..theme import theme_manager, make_mono_font
from ...core.service_mgr import ServiceManager
from ...models.service_item import ServiceItem
from ...models.service_model import ServiceTableModel, ServiceFilterProxyModel


class _ServiceScanWorker(QThread):
    """Background worker to scan systemd services without blocking UI."""

    finished_scan = pyqtSignal(list)

    def __init__(self, mgr: ServiceManager, parent=None):
        super().__init__(parent)
        self.mgr = mgr

    def run(self):
        services = self.mgr.scan_services()
        self.finished_scan.emit(services)


class _ServiceLogWorker(QThread):
    """Background worker to fetch recent journalctl logs for a systemd unit."""

    logs_ready = pyqtSignal(str, str)

    def __init__(self, service_name: str, parent=None):
        super().__init__(parent)
        self.service_name = service_name

    def run(self):
        try:
            res = subprocess.run(
                ["journalctl", "-u", self.service_name, "-n", "25", "--no-pager", "-o", "short"],
                capture_output=True,
                text=True,
                timeout=4,
            )
            output = res.stdout.strip() or res.stderr.strip() or "No journal entries found."
        except Exception as e:
            output = f"Unable to read logs: {e}"
        self.logs_ready.emit(self.service_name, output)


class ServiceItemDelegate(QStyledItemDelegate):
    """Custom delegate rendering rounded status pills in the Status column."""

    def paint(self, painter: QPainter, option, index):
        if index.column() != 1:
            super().paint(painter, option, index)
            return

        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        super().paint(painter, option, index)

        status = str(index.data(Qt.ItemDataRole.DisplayRole) or "").lower()
        if status == "active":
            bg = QColor(16, 185, 129, 36)
            dot = QColor("#10b981")
        elif status == "failed":
            bg = QColor(239, 68, 68, 45)
            dot = QColor("#ef4444")
        else:
            bg = QColor(113, 113, 122, 30)
            dot = QColor("#71717a")

        pill_rect = QRectF(option.rect.adjusted(6, 5, -6, -5))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(bg)
        painter.drawRoundedRect(pill_rect, 6, 6)

        cx = pill_rect.left() + 10
        cy = pill_rect.center().y()
        painter.setBrush(dot)
        painter.drawEllipse(QRectF(cx - 3, cy - 3, 6, 6))
        painter.restore()


class ServicesTab(QWidget):
    """Systemd services management tab styled with Windows 11 Fluent UI."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.mgr = ServiceManager()
        self._all_services: List[ServiceItem] = []
        self._scan_worker: Optional[_ServiceScanWorker] = None
        self._log_worker: Optional[_ServiceLogWorker] = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 16)
        layout.setSpacing(12)

        # 1. Header Row: Title + Summary Chips + Loading Ring
        header_row = QHBoxLayout()
        header_row.setSpacing(10)
        self.title_lbl = TitleLabel("Services")
        header_row.addWidget(self.title_lbl)

        self.loading_ring = IndeterminateProgressRing(self)
        self.loading_ring.setFixedSize(18, 18)
        self.loading_ring.setStrokeWidth(2)
        self.loading_ring.hide()
        header_row.addWidget(self.loading_ring)
        header_row.addStretch()

        self.running_badge = CaptionLabel("● 0 Active")
        self.failed_badge = CaptionLabel("✕ 0 Failed")
        header_row.addWidget(self.running_badge)
        header_row.addWidget(self.failed_badge)
        layout.addLayout(header_row)

        # 2. Action Bar: Search + Filter + Action Buttons
        action_bar = QHBoxLayout()
        action_bar.setSpacing(8)

        self.search_input = SearchLineEdit()
        self.search_input.setPlaceholderText("Search service name or description (Ctrl+F)...")
        self.search_input.textChanged.connect(self._on_search_changed)
        action_bar.addWidget(self.search_input, 1)

        self.status_combo = ComboBox()
        self.status_combo.addItems(["All Services", "Active (Running)", "Inactive (Stopped)", "Failed"])
        self.status_combo.setCurrentIndex(0)
        self.status_combo.currentIndexChanged.connect(self._on_status_filter_changed)
        self.status_combo.setFixedWidth(165)
        action_bar.addWidget(self.status_combo)

        self.start_btn = PrimaryPushButton("Start", icon=FluentIcon.PLAY)
        self.start_btn.setEnabled(False)
        self.start_btn.clicked.connect(self._start_selected_service)
        action_bar.addWidget(self.start_btn)

        self.stop_btn = PushButton("Stop", icon=FluentIcon.PAUSE)
        self.stop_btn.setEnabled(False)
        self.stop_btn.clicked.connect(self._stop_selected_service)
        action_bar.addWidget(self.stop_btn)

        self.restart_btn = PushButton("Restart", icon=FluentIcon.SYNC)
        self.restart_btn.setEnabled(False)
        self.restart_btn.clicked.connect(self._restart_selected_service)
        action_bar.addWidget(self.restart_btn)

        layout.addLayout(action_bar)

        # 3. Services Table with Proxy Model & Custom Delegate
        self.source_model = ServiceTableModel(self)
        self.proxy_model = ServiceFilterProxyModel(self)
        self.proxy_model.setSourceModel(self.source_model)

        self.table = TableView(self)
        self.table.setModel(self.proxy_model)
        self.table.setItemDelegate(ServiceItemDelegate(self.table))
        self.table.setSortingEnabled(True)

        header = self.table.horizontalHeader()
        for col in range(4):
            header.setSectionResizeMode(col, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)

        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(34)
        self.table.setSelectionBehavior(TableView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(TableView.SelectionMode.SingleSelection)
        self.table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self._show_context_menu)
        self.table.selectionModel().selectionChanged.connect(self._on_selection_changed)

        layout.addWidget(self.table, 1)

        # 4. Toggleable Journalctl Log Drawer
        self.log_card = CardWidget()
        self.log_card.setVisible(False)
        log_layout = QVBoxLayout(self.log_card)
        log_layout.setContentsMargins(14, 10, 14, 10)
        log_layout.setSpacing(6)

        log_hdr = QHBoxLayout()
        self.log_title_lbl = CaptionLabel("Service Journal Logs")
        log_hdr.addWidget(self.log_title_lbl)
        log_hdr.addStretch()
        close_log_btn = PushButton("Hide Logs")
        close_log_btn.clicked.connect(lambda: self.log_card.setVisible(False))
        log_hdr.addWidget(close_log_btn)
        log_layout.addLayout(log_hdr)

        self.log_view = PlainTextEdit()
        self.log_view.setReadOnly(True)
        self.log_view.setFont(make_mono_font(9))
        self.log_view.setFixedHeight(130)
        log_layout.addWidget(self.log_view)
        layout.addWidget(self.log_card)

        # 5. Bottom Status Bar
        bottom_bar = QHBoxLayout()
        self.status_lbl = CaptionLabel("0 services")
        bottom_bar.addWidget(self.status_lbl)
        bottom_bar.addStretch()

        self.logs_btn = PushButton("View Logs", icon=FluentIcon.INFO)
        self.logs_btn.setEnabled(False)
        self.logs_btn.clicked.connect(self._load_selected_logs)
        bottom_bar.addWidget(self.logs_btn)

        self.refresh_btn = PushButton("Refresh", icon=FluentIcon.SYNC)
        self.refresh_btn.clicked.connect(self.reload_services)
        bottom_bar.addWidget(self.refresh_btn)

        layout.addLayout(bottom_bar)

        theme_manager.theme_changed.connect(self._apply_theme)
        self._apply_theme()

        # Initial Async Load
        self.reload_services()

    def _apply_theme(self):
        p = theme_manager.palette()
        self.title_lbl.setStyleSheet(f"font-size: 24px; font-weight: 700; color: {p.text_primary};")
        self.status_lbl.setStyleSheet(f"color: {p.text_secondary}; font-size: 12px;")
        self.log_title_lbl.setStyleSheet(f"color: {p.text_secondary}; font-size: 12px; font-weight: 600;")
        self.running_badge.setStyleSheet(
            f"background-color: rgba(16, 185, 129, 0.14); color: #10b981; "
            f"border-radius: 6px; padding: 3px 10px; font-size: 11px; font-weight: 600;"
        )
        self.failed_badge.setStyleSheet(
            f"background-color: rgba(239, 68, 68, 0.14); color: #ef4444; "
            f"border-radius: 6px; padding: 3px 10px; font-size: 11px; font-weight: 600;"
        )

    def reload_services(self):
        """Scan systemd services asynchronously and populate table."""
        if self._scan_worker and self._scan_worker.isRunning():
            return
        self.loading_ring.show()
        self.refresh_btn.setEnabled(False)
        self._scan_worker = _ServiceScanWorker(self.mgr, self)
        self._scan_worker.finished_scan.connect(self._on_scan_finished)
        self._scan_worker.start()

    def _on_scan_finished(self, services: List[ServiceItem]):
        self.loading_ring.hide()
        self.refresh_btn.setEnabled(True)
        self._all_services = services
        self.source_model.update_services(self._all_services)

        running_count = sum(1 for s in self._all_services if s.is_running)
        failed_count = sum(1 for s in self._all_services if s.is_failed)
        self.running_badge.setText(f"● {running_count} Active")
        self.failed_badge.setText(f"✕ {failed_count} Failed")
        self.status_lbl.setText(
            f"{len(self._all_services)} services total  •  {running_count} running  •  {failed_count} failed"
        )
        self._on_selection_changed()

    def _on_selection_changed(self):
        s = self._get_selected_service()
        if not s:
            self.start_btn.setEnabled(False)
            self.stop_btn.setEnabled(False)
            self.restart_btn.setEnabled(False)
            self.logs_btn.setEnabled(False)
            return
        self.start_btn.setEnabled(not s.is_running)
        self.stop_btn.setEnabled(s.is_running)
        self.restart_btn.setEnabled(True)
        self.logs_btn.setEnabled(True)

    def _load_selected_logs(self):
        s = self._get_selected_service()
        if not s:
            return
        self.log_card.setVisible(True)
        self.log_title_lbl.setText(f"Journal Logs — {s.name}")
        self.log_view.setPlainText("Loading recent journal entries...")
        self._log_worker = _ServiceLogWorker(s.name, self)
        self._log_worker.logs_ready.connect(self._on_logs_ready)
        self._log_worker.start()

    def _on_logs_ready(self, name: str, output: str):
        self.log_title_lbl.setText(f"Journal Logs — {name}")
        self.log_view.setPlainText(output)

    def _on_search_changed(self, text: str):
        self.proxy_model.set_filter_query(text)

    def _on_status_filter_changed(self, index: int):
        mapping = {0: "all", 1: "active", 2: "inactive", 3: "failed"}
        self.proxy_model.set_status_filter(mapping.get(index, "all"))

    def _get_selected_service(self) -> Optional[ServiceItem]:
        selected = self.table.selectionModel().selectedRows()
        if not selected:
            return None
        proxy_idx = selected[0]
        source_idx = self.proxy_model.mapToSource(proxy_idx)
        return self.source_model.get_service_at(source_idx.row())

    def _show_context_menu(self, pos: QPoint):
        service = self._get_selected_service()
        if not service:
            return

        menu = RoundMenu(parent=self)

        if service.is_running:
            act_stop = Action(FluentIcon.PAUSE, f"Stop ({service.name})", self)
            act_stop.triggered.connect(lambda: self._do_action("stop", service.name))
            menu.addAction(act_stop)
        else:
            act_start = Action(FluentIcon.PLAY, f"Start ({service.name})", self)
            act_start.triggered.connect(lambda: self._do_action("start", service.name))
            menu.addAction(act_start)

        act_restart = Action(FluentIcon.SYNC, "Restart Service", self)
        act_restart.triggered.connect(lambda: self._do_action("restart", service.name))
        menu.addAction(act_restart)

        act_logs = Action(FluentIcon.INFO, "View Journal Logs", self)
        act_logs.triggered.connect(self._load_selected_logs)
        menu.addAction(act_logs)

        menu.addSeparator()

        act_enable = Action(FluentIcon.POWER_BUTTON, "Enable (Start at boot)", self)
        act_enable.triggered.connect(lambda: self._do_action("enable", service.name))
        menu.addAction(act_enable)

        act_disable = Action(FluentIcon.CLOSE, "Disable from boot", self)
        act_disable.triggered.connect(lambda: self._do_action("disable", service.name))
        menu.addAction(act_disable)

        menu.addSeparator()

        act_copy = Action(FluentIcon.COPY, f"Copy Name ('{service.name}')", self)
        act_copy.triggered.connect(lambda: self._copy_to_clipboard(service.name))
        menu.addAction(act_copy)

        menu.exec(self.table.viewport().mapToGlobal(pos))

    def _start_selected_service(self):
        s = self._get_selected_service()
        if s:
            self._do_action("start", s.name)

    def _stop_selected_service(self):
        s = self._get_selected_service()
        if s:
            self._do_action("stop", s.name)

    def _restart_selected_service(self):
        s = self._get_selected_service()
        if s:
            self._do_action("restart", s.name)

    def _do_action(self, action: str, service_name: str):
        actions_map = {
            "start": self.mgr.start_service,
            "stop": self.mgr.stop_service,
            "restart": self.mgr.restart_service,
            "enable": self.mgr.enable_service,
            "disable": self.mgr.disable_service,
        }
        func = actions_map.get(action)
        if not func:
            return

        success, msg = func(service_name)
        if success:
            InfoBar.success("Success", msg, duration=2500, parent=self, position=InfoBarPosition.TOP_RIGHT)
            self.reload_services()
        else:
            InfoBar.error("Action Failed", msg, duration=4000, parent=self, position=InfoBarPosition.TOP_RIGHT)

    def _copy_to_clipboard(self, text: str):
        QApplication.clipboard().setText(text)
        InfoBar.info("Copied", f"Copied '{text}' to clipboard", duration=1500, parent=self, position=InfoBarPosition.TOP_RIGHT)
