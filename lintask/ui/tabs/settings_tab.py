"""Settings Tab for configuring update speed, themes, accent colors, desktop integration, and system info."""
import os
import platform
from PyQt6.QtCore import Qt, QUrl, QSize
from PyQt6.QtGui import QDesktopServices, QIcon
from PyQt6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
)
from qfluentwidgets import (
    TitleLabel,
    SubtitleLabel,
    CaptionLabel,
    CardWidget,
    ComboBox,
    PushButton,
    PrimaryPushButton,
    SwitchButton,
    SmoothScrollArea,
    FluentIcon,
    IconWidget,
    InfoBar,
    InfoBarPosition,
)

from ..theme import theme_manager, ACCENT_PRESETS
from ...utils.desktop_integration import (
    is_shortcut_installed,
    install_shortcut,
    remove_shortcut,
)


class _SettingCard(CardWidget):
    """Theme-aware Fluent setting card with icon, title, description, and right control."""

    def __init__(self, icon: FluentIcon, title: str, description: str, right_widget: QWidget, parent=None):
        super().__init__(parent)
        self.setMinimumHeight(72)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 12, 16, 12)
        layout.setSpacing(14)

        icon_widget = IconWidget(icon)
        icon_widget.setFixedSize(22, 22)
        layout.addWidget(icon_widget)

        text_layout = QVBoxLayout()
        text_layout.setSpacing(2)
        text_layout.setAlignment(Qt.AlignmentFlag.AlignVCenter)

        self.t_lbl = SubtitleLabel(title)
        text_layout.addWidget(self.t_lbl)

        self.d_lbl = CaptionLabel(description)
        self.d_lbl.setWordWrap(True)
        text_layout.addWidget(self.d_lbl)

        layout.addLayout(text_layout, 1)
        layout.addWidget(right_widget)
        self.apply_theme()

    def apply_theme(self):
        p = theme_manager.palette()
        self.t_lbl.setStyleSheet(f"font-size: 13px; font-weight: 600; color: {p.text_primary};")
        self.d_lbl.setStyleSheet(f"font-size: 11px; color: {p.text_secondary};")


class _AccentSwatchButton(QPushButton):
    """Circular color swatch button for selecting application accent color."""

    def __init__(self, name: str, color_hex: str, on_select, parent=None):
        super().__init__(parent)
        self.color_hex = color_hex
        self.setFixedSize(24, 24)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip(name)
        self.clicked.connect(lambda: on_select(self.color_hex))
        self.set_selected(False)

    def set_selected(self, selected: bool):
        ring = "#ffffff" if theme_manager.is_dark() else "#18181b"
        border = f"2px solid {ring}" if selected else "2px solid transparent"
        self.setStyleSheet(
            f"QPushButton {{ background-color: {self.color_hex}; border: {border}; border-radius: 12px; }}"
            f"QPushButton:hover {{ border: 2px solid {ring}; }}"
        )


class SettingsTab(QWidget):
    """Settings and About tab styled with Windows 11 Fluent Design."""

    def __init__(self, main_window=None, parent=None):
        super().__init__(parent)
        self.main_window = main_window
        self._cards: list[_SettingCard] = []
        self._section_labels: list[CaptionLabel] = []
        self._swatch_buttons: list[_AccentSwatchButton] = []

        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(24, 20, 24, 20)
        main_layout.setSpacing(14)

        # Header Title
        self.title_lbl = TitleLabel("Settings")
        main_layout.addWidget(self.title_lbl)

        # Scrollable Settings Container
        scroll = SmoothScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setStyleSheet("border: none; background: transparent;")

        container = QWidget()
        container.setStyleSheet("background: transparent;")
        container.setMaximumWidth(880)
        layout = QVBoxLayout(container)
        layout.setContentsMargins(0, 0, 8, 0)
        layout.setSpacing(14)

        # ---------------- Section 1: Monitoring ----------------
        sec1_title = self._make_section_label("MONITORING & PERFORMANCE")
        layout.addWidget(sec1_title)

        self.speed_combo = ComboBox()
        self.speed_combo.addItems([
            "High (0.5 sec)",
            "Normal (1.0 sec) - Recommended",
            "Eco / Power Saving (2.0 sec)",
        ])
        interval_map = {0.5: 0, 1.0: 1, 2.0: 2}
        self.speed_combo.setCurrentIndex(interval_map.get(theme_manager.settings.update_interval, 1))
        self.speed_combo.currentIndexChanged.connect(self._on_speed_changed)
        self.speed_combo.setFixedWidth(230)

        card_speed = _SettingCard(
            FluentIcon.UPDATE,
            "Update Frequency",
            "Controls how frequently metrics and graphs are sampled from system sensors.",
            self.speed_combo,
        )
        self._cards.append(card_speed)
        layout.addWidget(card_speed)

        # ---------------- Section 2: Appearance ----------------
        sec2_title = self._make_section_label("APPEARANCE")
        layout.addWidget(sec2_title)

        self.theme_combo = ComboBox()
        self.theme_combo.addItems(["Dark Theme", "Light Theme"])
        self.theme_combo.setCurrentIndex(0 if theme_manager.is_dark() else 1)
        self.theme_combo.currentIndexChanged.connect(self._on_theme_changed)
        self.theme_combo.setFixedWidth(230)

        card_theme = _SettingCard(
            FluentIcon.PALETTE,
            "Application Theme",
            "Switch between Fluent Dark Mode and Light Mode across all graphs and tables.",
            self.theme_combo,
        )
        self._cards.append(card_theme)
        layout.addWidget(card_theme)

        # Accent Color Swatches
        swatch_wrap = QWidget()
        swatch_layout = QHBoxLayout(swatch_wrap)
        swatch_layout.setContentsMargins(0, 0, 0, 0)
        swatch_layout.setSpacing(8)
        current_accent = theme_manager.accent_color().lower()
        for name, hex_color in ACCENT_PRESETS:
            btn = _AccentSwatchButton(name, hex_color, self._on_accent_selected, swatch_wrap)
            btn.set_selected(hex_color.lower() == current_accent)
            self._swatch_buttons.append(btn)
            swatch_layout.addWidget(btn)

        card_accent = _SettingCard(
            FluentIcon.BRUSH,
            "Accent Color",
            "Personalize active highlights, buttons, and navigation indicators.",
            swatch_wrap,
        )
        self._cards.append(card_accent)
        layout.addWidget(card_accent)

        # ---------------- Section 3: Desktop Integration ----------------
        sec3_title = self._make_section_label("SYSTEM INTEGRATION")
        layout.addWidget(sec3_title)

        self.shortcut_btn = PushButton()
        self._update_shortcut_btn()
        self.shortcut_btn.clicked.connect(self._on_shortcut_clicked)
        self.shortcut_btn.setFixedWidth(230)

        self.card_shortcut = _SettingCard(
            FluentIcon.APPLICATION,
            "Linux Application Launcher",
            "Add or remove LinTask Manager shortcut in your system application menu.",
            self.shortcut_btn,
        )
        self._cards.append(self.card_shortcut)
        layout.addWidget(self.card_shortcut)

        self.tray_switch = SwitchButton()
        self.tray_switch.setChecked(theme_manager.settings.minimize_to_tray)
        self.tray_switch.setOnText("Enabled")
        self.tray_switch.setOffText("Disabled")
        self.tray_switch.checkedChanged.connect(self._on_tray_toggle)

        card_tray = _SettingCard(
            FluentIcon.SPEED_HIGH,
            "Minimize to Taskbar Tray on Close",
            "Keep LinTask monitoring system performance in the background when the window is closed.",
            self.tray_switch,
        )
        self._cards.append(card_tray)
        layout.addWidget(card_tray)

        # ---------------- Section 4: About & Environment ----------------
        sec4_title = self._make_section_label("ABOUT & SYSTEM ENVIRONMENT")
        layout.addWidget(sec4_title)

        self.about_card = CardWidget()
        self.about_card.setMinimumHeight(92)
        about_layout = QHBoxLayout(self.about_card)
        about_layout.setContentsMargins(16, 14, 16, 14)
        about_layout.setSpacing(16)

        logo_lbl = QLabel()
        logo_lbl.setFixedSize(44, 44)
        root_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
        icon_path = os.path.join(root_dir, "assets", "icons", "lintask.svg")
        if os.path.exists(icon_path):
            logo_lbl.setPixmap(QIcon(icon_path).pixmap(QSize(44, 44)))
        about_layout.addWidget(logo_lbl)

        about_text = QVBoxLayout()
        about_text.setSpacing(3)
        about_text.setAlignment(Qt.AlignmentFlag.AlignVCenter)

        self.title_about = SubtitleLabel("LinTask Manager  •  v0.1.0")
        about_text.addWidget(self.title_about)

        self.desc_about = CaptionLabel("Open source, Windows-style Task Manager for Linux  •  GPL-3.0 License")
        about_text.addWidget(self.desc_about)

        desktop_env = os.environ.get("XDG_CURRENT_DESKTOP", "Linux")
        self.env_about = CaptionLabel(
            f"OS: {platform.system()} {platform.release()}  •  Desktop: {desktop_env}  •  Python {platform.python_version()}"
        )
        about_text.addWidget(self.env_about)
        about_layout.addLayout(about_text, 1)

        github_btn = PrimaryPushButton("GitHub Repo", icon=FluentIcon.LINK)
        github_btn.setFixedWidth(145)
        github_btn.clicked.connect(self._open_github)
        about_layout.addWidget(github_btn)

        layout.addWidget(self.about_card)
        layout.addStretch()

        scroll.setWidget(container)
        main_layout.addWidget(scroll, 1)

        theme_manager.theme_changed.connect(self._apply_theme)
        self._apply_theme()

    def _make_section_label(self, text: str) -> CaptionLabel:
        lbl = CaptionLabel(text)
        self._section_labels.append(lbl)
        return lbl

    def _apply_theme(self):
        p = theme_manager.palette()
        self.title_lbl.setStyleSheet(f"font-size: 24px; font-weight: 700; color: {p.text_primary};")
        for lbl in self._section_labels:
            lbl.setStyleSheet(
                f"font-weight: 700; color: {p.text_muted}; font-size: 11px; letter-spacing: 0.6px; margin-top: 4px;"
            )
        for card in self._cards:
            card.apply_theme()
        self.title_about.setStyleSheet(f"font-size: 14px; font-weight: 600; color: {p.text_primary};")
        self.desc_about.setStyleSheet(f"font-size: 11px; color: {p.text_secondary};")
        self.env_about.setStyleSheet(f"font-size: 11px; color: {p.text_muted};")

        current_accent = theme_manager.accent_color().lower()
        for btn in self._swatch_buttons:
            btn.set_selected(btn.color_hex.lower() == current_accent)

    def _on_speed_changed(self, index: int):
        intervals = [0.5, 1.0, 2.0]
        if index < len(intervals):
            new_interval = intervals[index]
            theme_manager.settings.update_interval = new_interval
            if self.main_window and hasattr(self.main_window, "collector"):
                self.main_window.collector.interval_sec = new_interval
            InfoBar.success(
                "Update Frequency Changed",
                f"Sampling interval set to {new_interval}s.",
                duration=2000,
                parent=self,
                position=InfoBarPosition.TOP_RIGHT,
            )

    def _on_theme_changed(self, index: int):
        theme_manager.set_dark(index == 0)

    def _on_accent_selected(self, color_hex: str):
        theme_manager.set_accent(color_hex)

    def _update_shortcut_btn(self):
        if is_shortcut_installed():
            self.shortcut_btn.setText("Remove from Menu")
        else:
            self.shortcut_btn.setText("Add to App Menu")

    def _on_shortcut_clicked(self):
        if is_shortcut_installed():
            success, msg = remove_shortcut()
            if success:
                InfoBar.info("Removed", msg, duration=2500, parent=self, position=InfoBarPosition.TOP_RIGHT)
            else:
                InfoBar.error("Error", msg, duration=3500, parent=self, position=InfoBarPosition.TOP_RIGHT)
        else:
            success, msg = install_shortcut()
            if success:
                InfoBar.success("Installed", msg, duration=2500, parent=self, position=InfoBarPosition.TOP_RIGHT)
            else:
                InfoBar.error("Error", msg, duration=3500, parent=self, position=InfoBarPosition.TOP_RIGHT)
        self._update_shortcut_btn()

    def _on_tray_toggle(self, checked: bool):
        theme_manager.settings.minimize_to_tray = checked
        if self.main_window:
            self.main_window.minimize_to_tray = checked

    def _open_github(self):
        QDesktopServices.openUrl(QUrl("https://github.com/mantran1122/OpenSource"))
