"""Advanced Processes Tab with Fluent TableView, custom delegates, selection preservation, and inspector."""
from typing import List, Optional
from PyQt6.QtCore import Qt, QPoint, QRectF
from PyQt6.QtGui import QColor, QPainter
from PyQt6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QHeaderView,
    QStyledItemDelegate,
    QApplication,
)
from qfluentwidgets import (
    SearchLineEdit,
    PrimaryPushButton,
    PushButton,
    TableView,
    CaptionLabel,
    TitleLabel,
    SegmentedWidget,
    CardWidget,
    RoundMenu,
    Action,
    FluentIcon,
    InfoBar,
    InfoBarPosition,
    MessageBox,
)

from ..theme import theme_manager, make_mono_font
from ...models.process_info import ProcessInfo
from ...models.process_model import ProcessTableModel, ProcessFilterProxyModel
from ...core.process_mgr import ProcessManager


class ProcessItemDelegate(QStyledItemDelegate):
    """Custom delegate rendering status pills and inline heatmap bars for CPU & Memory."""

    def paint(self, painter: QPainter, option, index):
        col = index.column()
        if col not in (2, 3, 4):
            super().paint(painter, option, index)
            return

        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        p = theme_manager.palette()

        # Draw selection/hover background normally first
        super().paint(painter, option, index)

        rect = option.rect
        if col == 2:
            # Status Pill
            status = str(index.data(Qt.ItemDataRole.DisplayRole) or "").lower()
            if status == "running":
                dot_color = QColor("#10b981")
            elif status == "stopped":
                dot_color = QColor("#f59e0b")
            elif status == "zombie":
                dot_color = QColor("#ef4444")
            else:
                dot_color = QColor(p.text_muted)

            dot_r = 3.5
            cx = rect.left() + 12
            cy = rect.center().y()
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(dot_color)
            painter.drawEllipse(QRectF(cx - dot_r, cy - dot_r, dot_r * 2, dot_r * 2))

        elif col == 3:
            # CPU % inline heatmap bar
            cpu_val = float(index.data(Qt.ItemDataRole.UserRole) or 0.0)
            if cpu_val >= 1.0:
                ratio = min(1.0, cpu_val / 100.0)
                if cpu_val >= 50.0:
                    bar_color = QColor(239, 68, 68, 65)
                elif cpu_val >= 20.0:
                    bar_color = QColor(245, 158, 11, 60)
                else:
                    bar_color = QColor(59, 130, 246, 50)
                bar_rect = QRectF(
                    rect.left() + 4,
                    rect.top() + 5,
                    max(4.0, (rect.width() - 8) * ratio),
                    rect.height() - 10,
                )
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(bar_color)
                painter.drawRoundedRect(bar_rect, 4, 4)

        elif col == 4:
            # Memory inline heatmap bar (scale relative to 2 GB)
            mem_bytes = int(index.data(Qt.ItemDataRole.UserRole) or 0)
            if mem_bytes >= 100 * 1024 * 1024:
                ratio = min(1.0, mem_bytes / (2.0 * 1024 * 1024 * 1024))
                bar_color = QColor(139, 92, 246, 55)
                bar_rect = QRectF(
                    rect.left() + 4,
                    rect.top() + 5,
                    max(4.0, (rect.width() - 8) * ratio),
                    rect.height() - 10,
                )
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(bar_color)
                painter.drawRoundedRect(bar_rect, 4, 4)

        painter.restore()


class ProcessesTab(QWidget):
    """Processes table tab styled with QFluentWidgets and Windows 11 Fluent UX."""

    def __init__(self, process_mgr: ProcessManager = None, parent=None):
        super().__init__(parent)
        self.process_mgr = process_mgr or ProcessManager()
        self._selected_pid: Optional[int] = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 16)
        layout.setSpacing(12)

        # Header Row: Title + Quick Filter Pills
        header_row = QHBoxLayout()
        self.title_lbl = TitleLabel("Processes")
        header_row.addWidget(self.title_lbl)
        header_row.addStretch()

        self.filter_seg = SegmentedWidget()
        self.filter_seg.addItem("all", "All")
        self.filter_seg.addItem("high_cpu", "High CPU")
        self.filter_seg.addItem("high_mem", "High RAM")
        self.filter_seg.addItem("my_user", "My User")
        self.filter_seg.setCurrentItem("all")
        self.filter_seg.currentItemChanged.connect(self._on_quick_filter_changed)
        header_row.addWidget(self.filter_seg)
        layout.addLayout(header_row)

        # Top Bar: Search input + End Task
        top_bar = QHBoxLayout()
        top_bar.setSpacing(10)

        self.search_input = SearchLineEdit()
        self.search_input.setPlaceholderText("Search process name, PID, or user (Ctrl+F)...")
        self.search_input.textChanged.connect(self._on_search_changed)
        top_bar.addWidget(self.search_input, 1)

        self.end_task_btn = PrimaryPushButton("End Task", icon=FluentIcon.DELETE)
        self.end_task_btn.setEnabled(False)
        self.end_task_btn.setStyleSheet("""
            PrimaryPushButton {
                background-color: #ef4444;
                border: 1px solid #dc2626;
                color: #ffffff;
                font-weight: 600;
                border-radius: 6px;
                padding: 6px 16px;
            }
            PrimaryPushButton:hover {
                background-color: #dc2626;
            }
            PrimaryPushButton:pressed {
                background-color: #b91c1c;
            }
            PrimaryPushButton:disabled {
                background-color: #52525b;
                border-color: #52525b;
                color: #a1a1aa;
            }
        """)
        self.end_task_btn.clicked.connect(self._end_selected_task)
        top_bar.addWidget(self.end_task_btn)
        layout.addLayout(top_bar)

        # Table View with Proxy Model + Custom Delegate
        self.source_model = ProcessTableModel(self)
        self.proxy_model = ProcessFilterProxyModel(self)
        self.proxy_model.setSourceModel(self.source_model)

        self.table = TableView(self)
        self.table.setModel(self.proxy_model)
        self.table.setItemDelegate(ProcessItemDelegate(self.table))
        self.table.setSortingEnabled(True)

        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for col in range(1, 8):
            header.setSectionResizeMode(col, QHeaderView.ResizeMode.ResizeToContents)

        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(34)
        self.table.setSelectionBehavior(TableView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(TableView.SelectionMode.SingleSelection)
        self.table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self._show_context_menu)
        self.table.selectionModel().selectionChanged.connect(self._on_selection_changed)

        self.table.sortByColumn(3, Qt.SortOrder.DescendingOrder)
        layout.addWidget(self.table, 1)

        # Bottom Inspector Card
        self.inspector_card = CardWidget()
        self.inspector_card.setFixedHeight(48)
        insp_layout = QHBoxLayout(self.inspector_card)
        insp_layout.setContentsMargins(14, 6, 14, 6)
        insp_layout.setSpacing(10)

        self.status_lbl = CaptionLabel("0 processes running")
        self.status_lbl.setFont(make_mono_font(9))
        insp_layout.addWidget(self.status_lbl)

        self.insp_detail_lbl = CaptionLabel("Select a process to inspect or manage")
        insp_layout.addWidget(self.insp_detail_lbl, 1)

        self.copy_pid_btn = PushButton("Copy PID", icon=FluentIcon.COPY)
        self.copy_pid_btn.setEnabled(False)
        self.copy_pid_btn.clicked.connect(self._copy_selected_pid)
        insp_layout.addWidget(self.copy_pid_btn)

        self.open_loc_btn = PushButton("Open Folder", icon=FluentIcon.FOLDER)
        self.open_loc_btn.setEnabled(False)
        self.open_loc_btn.clicked.connect(self._open_selected_location)
        insp_layout.addWidget(self.open_loc_btn)

        layout.addWidget(self.inspector_card)

        theme_manager.theme_changed.connect(self._apply_theme)
        self._apply_theme()

    def _apply_theme(self):
        p = theme_manager.palette()
        self.title_lbl.setStyleSheet(f"font-size: 24px; font-weight: 700; color: {p.text_primary};")
        self.status_lbl.setStyleSheet(f"color: {p.text_secondary}; font-size: 12px; font-weight: 600;")
        self.insp_detail_lbl.setStyleSheet(f"color: {p.text_muted}; font-size: 12px;")

    def update_processes(self, processes: List[ProcessInfo]):
        """Slot called from background MetricsCollector thread while preserving selection & scroll."""
        v_bar = self.table.verticalScrollBar()
        scroll_val = v_bar.value()
        selected_pid = self._selected_pid

        self.source_model.update_processes(processes)
        self.status_lbl.setText(f"{len(processes)} processes")

        if selected_pid is not None:
            src_row = self.source_model.find_row_by_pid(selected_pid)
            if src_row >= 0:
                src_idx = self.source_model.index(src_row, 0)
                proxy_idx = self.proxy_model.mapFromSource(src_idx)
                if proxy_idx.isValid():
                    self.table.selectRow(proxy_idx.row())

        v_bar.setValue(scroll_val)

    def _on_search_changed(self, text: str):
        self.proxy_model.set_filter_query(text)

    def _on_quick_filter_changed(self, key: str):
        self.proxy_model.set_quick_filter(key)

    def _on_selection_changed(self):
        proc = self._get_selected_process()
        if proc:
            self._selected_pid = proc.pid
            self.end_task_btn.setEnabled(True)
            self.copy_pid_btn.setEnabled(True)
            self.open_loc_btn.setEnabled(True)
            self.insp_detail_lbl.setText(
                f"Selected: {proc.name} (PID {proc.pid})  •  User: {proc.user}  •  Threads: {proc.num_threads}"
            )
        else:
            self._selected_pid = None
            self.end_task_btn.setEnabled(False)
            self.copy_pid_btn.setEnabled(False)
            self.open_loc_btn.setEnabled(False)
            self.insp_detail_lbl.setText("Select a process to inspect or manage")

    def _get_selected_process(self) -> Optional[ProcessInfo]:
        selected_indexes = self.table.selectionModel().selectedRows()
        if not selected_indexes:
            return None
        proxy_idx = selected_indexes[0]
        source_idx = self.proxy_model.mapToSource(proxy_idx)
        return self.source_model.get_process_at(source_idx.row())

    def _show_context_menu(self, pos: QPoint):
        """Display Windows 11 Fluent context menu on right-click."""
        proc = self._get_selected_process()
        if not proc:
            return

        menu = RoundMenu(parent=self)

        act_end = Action(FluentIcon.DELETE, f"End Task ({proc.name})", self)
        act_end.triggered.connect(lambda: self._do_terminate(proc.pid))
        menu.addAction(act_end)

        act_kill = Action(FluentIcon.CLOSE, "Force Kill (SIGKILL)", self)
        act_kill.triggered.connect(lambda: self._confirm_force_kill(proc))
        menu.addAction(act_kill)

        menu.addSeparator()

        if proc.status.lower() == "stopped":
            act_pause = Action(FluentIcon.PLAY, "Resume Process (SIGCONT)", self)
            act_pause.triggered.connect(lambda: self._do_resume(proc.pid))
        else:
            act_pause = Action(FluentIcon.PAUSE, "Pause Process (SIGSTOP)", self)
            act_pause.triggered.connect(lambda: self._do_pause(proc.pid))
        menu.addAction(act_pause)

        priority_menu = RoundMenu("Set Priority", self)
        priorities = [
            ("High (-10)", -10),
            ("Above Normal (-5)", -5),
            ("Normal (0)", 0),
            ("Below Normal (5)", 5),
            ("Low (10)", 10),
        ]
        for name, nice_val in priorities:
            act_p = Action(name, self)
            act_p.triggered.connect(lambda _, nv=nice_val: self._do_set_priority(proc.pid, nv))
            priority_menu.addAction(act_p)
        menu.addMenu(priority_menu)

        menu.addSeparator()

        act_open_loc = Action(FluentIcon.FOLDER, "Open File Location", self)
        act_open_loc.triggered.connect(lambda: self._do_open_location(proc.pid))
        menu.addAction(act_open_loc)

        act_copy_pid = Action(FluentIcon.COPY, f"Copy PID ({proc.pid})", self)
        act_copy_pid.triggered.connect(lambda: self._copy_to_clipboard(str(proc.pid)))
        menu.addAction(act_copy_pid)

        menu.exec(self.table.viewport().mapToGlobal(pos))

    def _confirm_force_kill(self, proc: ProcessInfo):
        box = MessageBox(
            "Force Kill Process",
            f"Send SIGKILL to '{proc.name}' (PID {proc.pid})? Unsaved data may be lost.",
            self.window(),
        )
        if box.exec():
            self._do_force_kill(proc.pid)

    # ----------------- Actions & Toast Notifications -----------------

    def _end_selected_task(self):
        proc = self._get_selected_process()
        if proc:
            self._do_terminate(proc.pid)

    def _copy_selected_pid(self):
        proc = self._get_selected_process()
        if proc:
            self._copy_to_clipboard(str(proc.pid))

    def _open_selected_location(self):
        proc = self._get_selected_process()
        if proc:
            self._do_open_location(proc.pid)

    def _do_terminate(self, pid: int):
        success, msg = self.process_mgr.terminate_process(pid)
        if success:
            InfoBar.success("Success", msg, duration=2500, parent=self, position=InfoBarPosition.TOP_RIGHT)
        else:
            InfoBar.error("Failed", msg, duration=3500, parent=self, position=InfoBarPosition.TOP_RIGHT)

    def _do_force_kill(self, pid: int):
        success, msg = self.process_mgr.kill_process(pid)
        if success:
            InfoBar.success("Success", msg, duration=2500, parent=self, position=InfoBarPosition.TOP_RIGHT)
        else:
            InfoBar.error("Failed", msg, duration=3500, parent=self, position=InfoBarPosition.TOP_RIGHT)

    def _do_pause(self, pid: int):
        success, msg = self.process_mgr.pause_process(pid)
        if success:
            InfoBar.info("Paused", msg, duration=2500, parent=self, position=InfoBarPosition.TOP_RIGHT)
        else:
            InfoBar.warning("Warning", msg, duration=3000, parent=self, position=InfoBarPosition.TOP_RIGHT)

    def _do_resume(self, pid: int):
        success, msg = self.process_mgr.resume_process(pid)
        if success:
            InfoBar.info("Resumed", msg, duration=2500, parent=self, position=InfoBarPosition.TOP_RIGHT)
        else:
            InfoBar.warning("Warning", msg, duration=3000, parent=self, position=InfoBarPosition.TOP_RIGHT)

    def _do_set_priority(self, pid: int, nice_val: int):
        success, msg = self.process_mgr.set_priority(pid, nice_val)
        if success:
            InfoBar.success("Priority Updated", msg, duration=2500, parent=self, position=InfoBarPosition.TOP_RIGHT)
        else:
            InfoBar.error("Permission Denied", msg, duration=3500, parent=self, position=InfoBarPosition.TOP_RIGHT)

    def _do_open_location(self, pid: int):
        success, msg = self.process_mgr.open_file_location(pid)
        if not success:
            InfoBar.warning("Notice", msg, duration=3000, parent=self, position=InfoBarPosition.TOP_RIGHT)

    def _copy_to_clipboard(self, text: str):
        QApplication.clipboard().setText(text)
        InfoBar.info("Copied", f"Copied '{text}' to clipboard", duration=1500, parent=self, position=InfoBarPosition.TOP_RIGHT)
