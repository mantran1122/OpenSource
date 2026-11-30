"""Centralized Design System, Theme Engine, and Persistent Settings for LinTask Manager."""
from dataclasses import dataclass
from PyQt6.QtCore import QObject, pyqtSignal, QSettings
from PyQt6.QtGui import QFont
from qfluentwidgets import setTheme, setThemeColor, Theme


@dataclass(frozen=True)
class ThemePalette:
    """Semantic color tokens for Dark and Light Fluent themes."""
    is_dark: bool
    bg_canvas: str
    bg_surface: str
    bg_surface_elevated: str
    bg_surface_hover: str
    border_subtle: str
    border_active: str
    text_primary: str
    text_secondary: str
    text_muted: str
    grid_line: str
    badge_bg: str
    # Domain colors
    cpu: str = "#3b82f6"
    memory: str = "#8b5cf6"
    disk: str = "#10b981"
    network: str = "#f59e0b"
    danger: str = "#ef4444"
    success: str = "#10b981"
    warning: str = "#f59e0b"


DARK_PALETTE = ThemePalette(
    is_dark=True,
    bg_canvas="#18181b",
    bg_surface="#202024",
    bg_surface_elevated="#27272c",
    bg_surface_hover="#2e2e34",
    border_subtle="#2e2e36",
    border_active="#3f3f48",
    text_primary="#f4f4f5",
    text_secondary="#a1a1aa",
    text_muted="#71717a",
    grid_line="#3f3f46",
    badge_bg="#27272a",
)

LIGHT_PALETTE = ThemePalette(
    is_dark=False,
    bg_canvas="#f4f4f5",
    bg_surface="#ffffff",
    bg_surface_elevated="#fafafa",
    bg_surface_hover="#f0f0f3",
    border_subtle="#e4e4e7",
    border_active="#d4d4d8",
    text_primary="#18181b",
    text_secondary="#52525b",
    text_muted="#71717a",
    grid_line="#d4d4d8",
    badge_bg="#e4e4e7",
)

ACCENT_PRESETS = [
    ("Fluent Blue", "#0078d4"),
    ("Electric Violet", "#8b5cf6"),
    ("Emerald Green", "#10b981"),
    ("Amber Gold", "#f59e0b"),
    ("Crimson Rose", "#f43f5e"),
    ("Cyan Sky", "#06b6d4"),
]


def make_app_font() -> QFont:
    """Create a clean cross-distro sans-serif QFont with proper family fallback."""
    font = QFont()
    font.setFamilies(["Inter", "Segoe UI", "Ubuntu", "Cantarell", "Noto Sans", "sans-serif"])
    font.setPointSize(10)
    return font


def make_mono_font(point_size: int = 10, bold: bool = False) -> QFont:
    """Create a monospace/tabular font for live telemetry numbers and logs."""
    font = QFont()
    font.setFamilies(["JetBrains Mono", "Fira Code", "Ubuntu Mono", "DejaVu Sans Mono", "monospace"])
    font.setPointSize(point_size)
    font.setBold(bold)
    return font


class AppSettings:
    """Persistent user preferences backed by QSettings."""

    def __init__(self):
        self._qs = QSettings("LinTask", "LinTaskManager")

    @property
    def dark_mode(self) -> bool:
        val = self._qs.value("appearance/dark_mode", True)
        if isinstance(val, str):
            return val.lower() == "true"
        return bool(val)

    @dark_mode.setter
    def dark_mode(self, value: bool):
        self._qs.setValue("appearance/dark_mode", bool(value))

    @property
    def accent_color(self) -> str:
        return str(self._qs.value("appearance/accent_color", "#0078d4"))

    @accent_color.setter
    def accent_color(self, color: str):
        self._qs.setValue("appearance/accent_color", color)

    @property
    def update_interval(self) -> float:
        try:
            return float(self._qs.value("monitoring/interval", 1.0))
        except (TypeError, ValueError):
            return 1.0

    @update_interval.setter
    def update_interval(self, interval: float):
        self._qs.setValue("monitoring/interval", float(interval))

    @property
    def minimize_to_tray(self) -> bool:
        val = self._qs.value("system/minimize_to_tray", True)
        if isinstance(val, str):
            return val.lower() == "true"
        return bool(val)

    @minimize_to_tray.setter
    def minimize_to_tray(self, value: bool):
        self._qs.setValue("system/minimize_to_tray", bool(value))

    @property
    def window_geometry(self):
        return self._qs.value("window/geometry", None)

    @window_geometry.setter
    def window_geometry(self, geom):
        self._qs.setValue("window/geometry", geom)


class ThemeManager(QObject):
    """Global theme coordinator emitting `theme_changed` when Dark/Light or Accent updates."""

    theme_changed = pyqtSignal()

    def __init__(self):
        super().__init__()
        self.settings = AppSettings()
        self._is_dark = self.settings.dark_mode
        self._accent = self.settings.accent_color

    def is_dark(self) -> bool:
        return self._is_dark

    def palette(self) -> ThemePalette:
        return DARK_PALETTE if self._is_dark else LIGHT_PALETTE

    def accent_color(self) -> str:
        return self._accent

    def apply_initial_theme(self):
        """Apply persisted theme and accent color at startup."""
        setTheme(Theme.DARK if self._is_dark else Theme.LIGHT)
        setThemeColor(self._accent)

    def set_dark(self, dark: bool):
        self._is_dark = bool(dark)
        self.settings.dark_mode = self._is_dark
        setTheme(Theme.DARK if self._is_dark else Theme.LIGHT)
        self.theme_changed.emit()

    def set_accent(self, color: str):
        self._accent = color
        self.settings.accent_color = color
        setThemeColor(color)
        self.theme_changed.emit()


theme_manager = ThemeManager()
