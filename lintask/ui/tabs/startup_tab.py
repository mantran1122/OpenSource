"""Startup Apps tab showing autostart desktop entries with Fluent toggles, theme icons, and filters."""
from typing import List
from PyQt6.QtCore import Qt, QSize
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QFileDialog,
    QSizePolicy,
)
from qfluentwidgets import (
    TitleLabel,
    SubtitleLabel,
    CaptionLabel,
    SearchLineEdit,
    PrimaryPushButton,
    PushButton,
    TransparentToolButton,
    SwitchButton,
    CardWidget,
    SmoothScrollArea,
    SegmentedWidget,
    FluentIcon,
    InfoBar,
    InfoBarPosition,
    MessageBoxBase,
    LineEdit,
)

from ..theme import theme_manager, make_mono_font
from ...core.startup_mgr import StartupManager
from ...models.startup_item import StartupItem

_BADGE_COLORS = [
    ("#0284c7", "#0369a1"),
    ("#7c3aed", "#5b21b6"),
    ("#059669", "#047857"),
    ("#d97706", "#b45309"),
    ("#db2777", "#9d174d"),
    ("#0891b2", "#0e7490"),
]


class AddStartupDialog(MessageBoxBase):
    """Fluent dialog to input new startup application details."""

    def __init__(self, parent=None):
        super().__init__(parent)
        p = theme_manager.palette()
        self.titleLabel = SubtitleLabel("Add Startup Application", self)
        self.titleLabel.setStyleSheet(f"font-size: 16px; font-weight: bold; color: {p.text_primary};")

        self.name_edit = LineEdit(self)
        self.name_edit.setPlaceholderText("Application Name (e.g. My Script)")

        cmd_layout = QHBoxLayout()
        self.cmd_edit = LineEdit(self)
        self.cmd_edit.setPlaceholderText("Executable or command (e.g. /usr/bin/discord)")
        self.browse_btn = PushButton("Browse...", self)
        self.browse_btn.clicked.connect(self._browse_file)
        cmd_layout.addWidget(self.cmd_edit, 1)
        cmd_layout.addWidget(self.browse_btn)

        self.comment_edit = LineEdit(self)
        self.comment_edit.setPlaceholderText("Optional description")

        self.viewLayout.addWidget(self.titleLabel)
        self.viewLayout.addWidget(self.name_edit)
        self.viewLayout.addLayout(cmd_layout)
        self.viewLayout.addWidget(self.comment_edit)

        self.widget.setMinimumWidth(440)

    def _browse_file(self):
        file_path, _ = QFileDialog.getOpenFileName(self, "Select Executable", "/usr/bin")
        if file_path:
            self.cmd_edit.setText(file_path)


class StartupItemCard(CardWidget):
    """Card widget representing an autostart application."""

    def __init__(self, item: StartupItem, on_toggle, on_delete, parent=None):
        super().__init__(parent)
        self.item = item
        self.on_toggle = on_toggle
        self.on_delete = on_delete

        self.setFixedHeight(76)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 10, 16, 10)
        layout.setSpacing(14)

        # 1. App Icon (from theme) or deterministic color-hashed initial badge
        badge = QLabel()
        badge.setFixedSize(40, 40)
        badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        theme_icon = QIcon.fromTheme(item.icon) if getattr(item, "icon", "") else QIcon()
        if not theme_icon.isNull():
            badge.setPixmap(theme_icon.pixmap(QSize(32, 32)))
            badge.setStyleSheet("background: transparent;")
        else:
            c1, c2 = _BADGE_COLORS[sum(ord(ch) for ch in (item.name or "A")) % len(_BADGE_COLORS)]
            badge.setText(item.name[0].upper() if item.name else "A")
            badge.setStyleSheet(
                f"background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 {c1}, stop:1 {c2}); "
                "color: #ffffff; font-size: 16px; font-weight: bold; border-radius: 20px;"
            )
        layout.addWidget(badge)

        # 2. Middle info
        info_layout = QVBoxLayout()
        info_layout.setSpacing(2)
        info_layout.setAlignment(Qt.AlignmentFlag.AlignVCenter)

        title_row = QHBoxLayout()
        title_row.setSpacing(8)

        self.name_lbl = SubtitleLabel(item.name)
        title_row.addWidget(self.name_lbl)

        scope_text = "System" if item.is_system else "User"
        scope_color = "#38bdf8" if not item.is_system else "#a1a1aa"
        scope_bg = "rgba(56, 189, 248, 0.14)" if not item.is_system else "rgba(113, 113, 122, 0.16)"
        scope_badge = QLabel(scope_text)
        scope_badge.setStyleSheet(f"""
            background-color: {scope_bg};
            color: {scope_color};
            font-size: 10px;
            font-weight: 600;
            padding: 1px 7px;
            border-radius: 4px;
        """)
        title_row.addWidget(scope_badge)
        title_row.addStretch()
        info_layout.addLayout(title_row)

        self.cmd_lbl = CaptionLabel(item.command or item.comment or "No command specified")
        self.cmd_lbl.setFont(make_mono_font(9))
        info_layout.addWidget(self.cmd_lbl)

        layout.addLayout(info_layout, 1)

        # 3. Switch Toggle
        self.switch_btn = SwitchButton()
        self.switch_btn.setChecked(item.enabled)
        self.switch_btn.setOnText("Enabled")
        self.switch_btn.setOffText("Disabled")
        self.switch_btn.checkedChanged.connect(lambda checked: self.on_toggle(self.item, checked))
        layout.addWidget(self.switch_btn)

        # 4. Delete action (disabled for read-only system entries)
        self.del_btn = TransparentToolButton(FluentIcon.DELETE, self)
        if item.is_system:
            self.del_btn.setEnabled(False)
            self.del_btn.setToolTip("System-wide autostart entry (read-only)")
        else:
            self.del_btn.setToolTip("Delete Startup Item")
            self.del_btn.clicked.connect(lambda: self.on_delete(self.item))
        layout.addWidget(self.del_btn)

        self.apply_theme()

    def apply_theme(self):
        p = theme_manager.palette()
        self.name_lbl.setStyleSheet(f"font-size: 14px; font-weight: 600; color: {p.text_primary};")
        self.cmd_lbl.setStyleSheet(f"font-size: 11px; color: {p.text_muted};")


class StartupTab(QWidget):
    """Tab to list, search, filter, add, toggle, and manage startup applications."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.mgr = StartupManager()
        self._all_items: List[StartupItem] = []
        self._cards: List[StartupItemCard] = []
        self._filter_mode = "all"

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 16)
        layout.setSpacing(12)

        # Header Row: Title + Summary + Filter SegmentedWidget
        header_row = QHBoxLayout()
        header_left = QVBoxLayout()
        header_left.setSpacing(2)
        self.title_lbl = TitleLabel("Startup Apps")
        header_left.addWidget(self.title_lbl)
        self.summary_lbl = CaptionLabel("0 startup apps")
        header_left.addWidget(self.summary_lbl)
        header_row.addLayout(header_left, 1)

        self.filter_seg = SegmentedWidget()
        self.filter_seg.addItem("all", "All")
        self.filter_seg.addItem("enabled", "Enabled")
        self.filter_seg.addItem("disabled", "Disabled")
        self.filter_seg.addItem("user", "User")
        self.filter_seg.addItem("system", "System")
        self.filter_seg.setCurrentItem("all")
        self.filter_seg.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
        self.filter_seg.currentItemChanged.connect(self._on_filter_mode_changed)
        header_row.addWidget(self.filter_seg)
        layout.addLayout(header_row)

        # Top Action Bar: Search + Add + Refresh
        action_bar = QHBoxLayout()
        action_bar.setSpacing(10)

        self.search_input = SearchLineEdit()
        self.search_input.setFixedHeight(33)
        self.search_input.setPlaceholderText("Filter startup apps by name or command (Ctrl+F)...")
        self.search_input.textChanged.connect(self._apply_filters)
        action_bar.addWidget(self.search_input, 1)

        self.add_btn = PrimaryPushButton("Add App", icon=FluentIcon.ADD)
        self.add_btn.setFixedHeight(33)
        self.add_btn.clicked.connect(self._open_add_dialog)
        action_bar.addWidget(self.add_btn)

        self.refresh_btn = PushButton("Refresh", icon=FluentIcon.SYNC)
        self.refresh_btn.setFixedHeight(33)
        self.refresh_btn.clicked.connect(self.reload_items)
        action_bar.addWidget(self.refresh_btn)

        layout.addLayout(action_bar)

        # Scroll Area holding the cards
        self.scroll_area = SmoothScrollArea()
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setStyleSheet("border: none; background: transparent;")

        self.cards_container = QWidget()
        self.cards_container.setStyleSheet("background: transparent;")
        self.cards_layout = QVBoxLayout(self.cards_container)
        self.cards_layout.setContentsMargins(0, 0, 4, 0)
        self.cards_layout.setSpacing(10)
        self.cards_layout.addStretch()

        self.scroll_area.setWidget(self.cards_container)
        layout.addWidget(self.scroll_area, 1)

        theme_manager.theme_changed.connect(self._apply_theme)
        self._apply_theme()

        self.reload_items()

    def _apply_theme(self):
        p = theme_manager.palette()
        self.title_lbl.setStyleSheet(f"font-size: 24px; font-weight: 700; color: {p.text_primary};")
        self.summary_lbl.setStyleSheet(f"font-size: 12px; color: {p.text_secondary};")
        for card in self._cards:
            card.apply_theme()

    def reload_items(self):
        """Scan autostart directories and populate cards."""
        self._all_items = self.mgr.scan_startup_items()
        enabled_cnt = sum(1 for i in self._all_items if i.enabled)
        self.summary_lbl.setText(
            f"{len(self._all_items)} startup apps  •  {enabled_cnt} enabled  •  {len(self._all_items) - enabled_cnt} disabled"
        )
        self._apply_filters()

    def _on_filter_mode_changed(self, mode: str):
        self._filter_mode = mode
        self._apply_filters()

    def _apply_filters(self, *_):
        query = self.search_input.text().strip().lower()
        items = self._all_items

        if self._filter_mode == "enabled":
            items = [it for it in items if it.enabled]
        elif self._filter_mode == "disabled":
            items = [it for it in items if not it.enabled]
        elif self._filter_mode == "user":
            items = [it for it in items if not it.is_system]
        elif self._filter_mode == "system":
            items = [it for it in items if it.is_system]

        if query:
            items = [
                it for it in items
                if query in it.name.lower() or query in it.command.lower() or query in it.comment.lower()
            ]

        self._render_cards(items)

    def _render_cards(self, items: List[StartupItem]):
        """Clear and rebuild card widgets."""
        while self.cards_layout.count() > 1:
            item = self.cards_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        self._cards.clear()

        p = theme_manager.palette()
        if not items:
            empty_lbl = CaptionLabel("No startup applications found matching your criteria.")
            empty_lbl.setStyleSheet(f"color: {p.text_muted}; font-size: 13px; padding: 24px;")
            empty_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.cards_layout.insertWidget(0, empty_lbl)
            return

        for item in items:
            card = StartupItemCard(item, on_toggle=self._on_toggle, on_delete=self._on_delete, parent=self)
            self._cards.append(card)
            self.cards_layout.insertWidget(self.cards_layout.count() - 1, card)

    def _on_toggle(self, item: StartupItem, enabled: bool):
        success, msg = self.mgr.set_enabled(item, enabled)
        if success:
            item.enabled = enabled
            enabled_cnt = sum(1 for i in self._all_items if i.enabled)
            self.summary_lbl.setText(
                f"{len(self._all_items)} startup apps  •  {enabled_cnt} enabled  •  {len(self._all_items) - enabled_cnt} disabled"
            )
            InfoBar.success("Success", msg, duration=2000, parent=self, position=InfoBarPosition.TOP_RIGHT)
        else:
            InfoBar.error("Error", msg, duration=3500, parent=self, position=InfoBarPosition.TOP_RIGHT)

    def _on_delete(self, item: StartupItem):
        success, msg = self.mgr.delete_startup_item(item)
        if success:
            InfoBar.success("Deleted", msg, duration=2000, parent=self, position=InfoBarPosition.TOP_RIGHT)
            self.reload_items()
        else:
            InfoBar.warning("Cannot Delete", msg, duration=3500, parent=self, position=InfoBarPosition.TOP_RIGHT)

    def _open_add_dialog(self):
        dialog = AddStartupDialog(self.window())
        if dialog.exec():
            name = dialog.name_edit.text()
            cmd = dialog.cmd_edit.text()
            comment = dialog.comment_edit.text()
            success, msg = self.mgr.add_startup_item(name, cmd, comment)
            if success:
                InfoBar.success("App Added", msg, duration=2500, parent=self, position=InfoBarPosition.TOP_RIGHT)
                self.reload_items()
            else:
                InfoBar.error("Failed", msg, duration=3500, parent=self, position=InfoBarPosition.TOP_RIGHT)
