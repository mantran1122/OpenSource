"""Sidebar summary card widget with integrated live mini sparkline graph."""
from typing import Optional
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import QVBoxLayout, QHBoxLayout, QFrame
from qfluentwidgets import (
    CardWidget,
    SubtitleLabel,
    BodyLabel,
    CaptionLabel,
    FluentIcon,
    IconWidget,
)

from .live_graph import MiniSparklineWidget
from ..theme import theme_manager, make_mono_font


class StatCard(CardWidget):
    """Clickable modern Fluent card displaying metric overview with live mini sparkline graph."""

    card_clicked = pyqtSignal(str)

    def __init__(
        self,
        card_id: str,
        title: str,
        subtitle: str = "",
        accent_color: str = "#0078d4",
        fixed_range_y: Optional[tuple] = (0, 100),
        icon: Optional[FluentIcon] = None,
        parent=None,
    ):
        super().__init__(parent)
        self.card_id = card_id
        self.accent_color = accent_color
        self._is_active = False

        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(110)

        self.clicked.connect(lambda: self.card_clicked.emit(self.card_id))

        outer = QHBoxLayout(self)
        outer.setContentsMargins(6, 8, 12, 8)
        outer.setSpacing(8)

        # Rounded Active Indicator Pill (Windows 11 style)
        self.active_pill = QFrame()
        self.active_pill.setFixedSize(4, 34)
        outer.addWidget(self.active_pill, 0, Qt.AlignmentFlag.AlignVCenter)

        # Content Column
        layout = QVBoxLayout()
        layout.setContentsMargins(0, 2, 0, 0)
        layout.setSpacing(2)

        # Header: Icon + Title + Subtitle
        header_layout = QHBoxLayout()
        header_layout.setSpacing(6)

        if icon is not None:
            self.icon_widget = IconWidget(icon)
            self.icon_widget.setFixedSize(15, 15)
            header_layout.addWidget(self.icon_widget)

        self.title_label = SubtitleLabel(title)
        header_layout.addWidget(self.title_label)

        self.subtitle_label = CaptionLabel(subtitle)
        self.subtitle_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        header_layout.addWidget(self.subtitle_label, 1)

        layout.addLayout(header_layout)

        # Primary + Secondary value row
        val_row = QHBoxLayout()
        val_row.setSpacing(6)
        self.val_label = BodyLabel("--")
        self.val_label.setFont(make_mono_font(12, bold=True))
        val_row.addWidget(self.val_label)

        self.secondary_label = CaptionLabel("")
        self.secondary_label.setFont(make_mono_font(9))
        self.secondary_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        val_row.addWidget(self.secondary_label, 1)
        layout.addLayout(val_row)

        # Transparent QPainter sparkline
        self.sparkline = MiniSparklineWidget(
            max_points=40,
            fixed_range_y=fixed_range_y,
            line_color=accent_color,
            parent=self,
        )
        self.sparkline.setFixedHeight(36)
        layout.addWidget(self.sparkline)

        outer.addLayout(layout, 1)

        theme_manager.theme_changed.connect(self._update_style)
        self._update_style()

    def set_active(self, active: bool):
        """Set whether this card is currently selected."""
        self._is_active = active
        self._update_style()

    def update_data(self, val_text: str, graph_val: float = 0.0, subtitle: str = "", secondary_text: str = ""):
        """Update metrics and push point into mini sparkline."""
        self.val_label.setText(val_text)
        self.sparkline.push_value(graph_val)
        if subtitle:
            self.subtitle_label.setText(subtitle)
        if secondary_text is not None:
            self.secondary_label.setText(secondary_text)

    def _update_style(self):
        p = theme_manager.palette()
        self.title_label.setStyleSheet(f"font-size: 13px; font-weight: 600; color: {p.text_primary};")
        self.subtitle_label.setStyleSheet(f"color: {p.text_muted}; font-size: 11px;")
        self.val_label.setStyleSheet(f"font-size: 15px; font-weight: 700; color: {p.text_primary};")
        self.secondary_label.setStyleSheet(f"font-size: 11px; color: {p.text_secondary};")

        if self._is_active:
            self.active_pill.setStyleSheet(f"background-color: {self.accent_color}; border-radius: 2px;")
            self.setStyleSheet(f"""
                StatCard {{
                    background-color: {p.bg_surface_elevated};
                    border: 1px solid {p.border_active};
                    border-radius: 10px;
                }}
            """)
        else:
            self.active_pill.setStyleSheet("background-color: transparent; border-radius: 2px;")
            self.setStyleSheet(f"""
                StatCard {{
                    background-color: {p.bg_surface};
                    border: 1px solid {p.border_subtle};
                    border-radius: 10px;
                }}
                StatCard:hover {{
                    background-color: {p.bg_surface_hover};
                    border: 1px solid {p.border_active};
                }}
            """)
