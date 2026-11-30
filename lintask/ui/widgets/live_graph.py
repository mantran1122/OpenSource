"""High-performance real-time graph and sparkline widgets matching Fluent Design."""
from collections import deque
from typing import List, Optional

import pyqtgraph as pg
from PyQt6.QtCore import Qt, QPointF
from PyQt6.QtGui import QColor, QPainter, QPainterPath, QPen, QLinearGradient, QBrush
from PyQt6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout
from qfluentwidgets import CardWidget, CaptionLabel, BodyLabel

from ..theme import theme_manager, make_mono_font
from ...utils.formatters import format_speed

pg.setConfigOption("antialias", True)


def _make_vertical_gradient(color_hex: str, top_alpha: int = 80, height: float = 100.0) -> QBrush:
    """Create a smooth vertical QLinearGradient brush fading from accent at top to transparent at bottom."""
    c_top = QColor(color_hex)
    c_top.setAlpha(top_alpha)
    c_bot = QColor(color_hex)
    c_bot.setAlpha(0)
    # In pyqtgraph data coordinates, y=0 is bottom and y=height is top
    grad = QLinearGradient(0, 0, 0, height)
    grad.setColorAt(0.0, c_bot)
    grad.setColorAt(1.0, c_top)
    return QBrush(grad)


class MiniSparklineWidget(QWidget):
    """Ultra-lightweight pure-QPainter sparkline with transparent background, gradient fill, and live dot."""

    def __init__(
        self,
        max_points: int = 40,
        fixed_range_y: Optional[tuple] = (0, 100),
        line_color: str = "#0078d4",
        fill_color: Optional[str] = None,
        parent=None,
    ):
        super().__init__(parent)
        self.max_points = max_points
        self.fixed_range_y = fixed_range_y
        self.line_color = line_color
        self.data_buffer = deque([0.0] * max_points, maxlen=max_points)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

    def push_value(self, value: float):
        self.data_buffer.append(float(value))
        self.update()

    def paintEvent(self, event):
        w = self.width()
        h = self.height()
        if w <= 4 or h <= 4 or len(self.data_buffer) < 2:
            return

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        values = list(self.data_buffer)
        if self.fixed_range_y:
            y_min, y_max = self.fixed_range_y
        else:
            y_min = 0.0
            y_max = max(1.0, max(values) * 1.2)

        y_span = max(1e-6, y_max - y_min)
        pad_top = 4.0
        pad_bot = 2.0
        draw_h = max(1.0, h - pad_top - pad_bot)
        step_x = (w - 4.0) / (len(values) - 1)

        points: List[QPointF] = []
        for i, val in enumerate(values):
            norm = max(0.0, min(1.0, (val - y_min) / y_span))
            x = i * step_x
            y = pad_top + draw_h * (1.0 - norm)
            points.append(QPointF(x, y))

        # Area path
        area_path = QPainterPath()
        area_path.moveTo(points[0].x(), h)
        for pt in points:
            area_path.lineTo(pt)
        area_path.lineTo(points[-1].x(), h)
        area_path.closeSubpath()

        c_top = QColor(self.line_color)
        c_top.setAlpha(75)
        c_bot = QColor(self.line_color)
        c_bot.setAlpha(0)
        grad = QLinearGradient(0, 0, 0, h)
        grad.setColorAt(0.0, c_top)
        grad.setColorAt(1.0, c_bot)
        painter.fillPath(area_path, QBrush(grad))

        # Line path
        line_path = QPainterPath()
        line_path.moveTo(points[0])
        for pt in points[1:]:
            line_path.lineTo(pt)

        pen = QPen(QColor(self.line_color), 1.75)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)
        painter.drawPath(line_path)

        # Glowing dot at the latest point
        last_pt = points[-1]
        glow = QColor(self.line_color)
        glow.setAlpha(90)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(glow)
        painter.drawEllipse(last_pt, 4.5, 4.5)

        painter.setBrush(QColor(self.line_color))
        painter.drawEllipse(last_pt, 2.2, 2.2)


class _SpeedAxisItem(pg.AxisItem):
    """Custom Y-axis formatting raw bytes/sec into human-readable speed strings."""

    def tickStrings(self, values, scale, spacing):
        strings = []
        for v in values:
            if v < 0:
                strings.append("")
            elif v == 0:
                strings.append("0")
            else:
                strings.append(format_speed(v))
        return strings


class _TimeAxisItem(pg.AxisItem):
    """Custom X-axis showing -60s, -30s, Now."""

    def tickStrings(self, values, scale, spacing):
        labels = []
        for v in values:
            iv = int(round(v))
            if iv == 0:
                labels.append("Now")
            elif iv in (-59, -60, -30, -15):
                labels.append(f"{iv}s")
            else:
                labels.append("")
        return labels


class LiveGraphWidget(CardWidget):
    """Real-time scrolling line graph inside a Fluent CardWidget with gradient fill and hover crosshair."""

    def __init__(
        self,
        title: str = "",
        max_points: int = 60,
        fixed_range_y: Optional[tuple] = (0, 100),
        line_color: str = "#0078d4",
        fill_color: Optional[str] = None,
        y_unit: str = "%",
        parent=None,
    ):
        super().__init__(parent)
        self.max_points = max_points
        self.fixed_range_y = fixed_range_y
        self.line_color = line_color
        self.y_unit = y_unit

        self.data_buffer = deque([0.0] * max_points, maxlen=max_points)
        self.x_axis_values = list(range(-max_points + 1, 1))

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 12, 16, 12)
        layout.setSpacing(8)

        # Header Bar
        header = QHBoxLayout()
        self.header_label = CaptionLabel(title or "Utilization")
        header.addWidget(self.header_label)
        header.addStretch()

        self.hover_label = CaptionLabel("")
        self.hover_label.setFont(make_mono_font(9))
        header.addWidget(self.hover_label)

        self.live_val_label = BodyLabel(f"0.0{y_unit}")
        self.live_val_label.setFont(make_mono_font(10, bold=True))
        header.addWidget(self.live_val_label)
        layout.addLayout(header)

        # PlotWidget
        time_axis = _TimeAxisItem(orientation="bottom")
        self.plot_widget = pg.PlotWidget(axisItems={"bottom": time_axis})
        self.plot_widget.showGrid(x=True, y=True, alpha=0.09)
        self.plot_widget.setMouseEnabled(x=False, y=False)
        self.plot_widget.setMenuEnabled(False)
        self.plot_widget.hideButtons()
        self.plot_widget.setStyleSheet("border: none; background: transparent;")

        axis_bottom = self.plot_widget.getAxis("bottom")
        axis_bottom.setTicks([[(-59, "-60s"), (-30, "-30s"), (0, "Now")]])
        axis_left = self.plot_widget.getAxis("left")
        axis_left.setWidth(42)

        if fixed_range_y:
            self.plot_widget.setYRange(fixed_range_y[0], fixed_range_y[1], padding=0.02)

        pen = pg.mkPen(color=line_color, width=2.2)
        top_y = fixed_range_y[1] if fixed_range_y else 100.0
        brush = _make_vertical_gradient(line_color, top_alpha=75, height=top_y)

        self.curve = self.plot_widget.plot(
            self.x_axis_values,
            list(self.data_buffer),
            pen=pen,
            fillLevel=0,
            fillBrush=brush,
        )

        # Hover Crosshair
        self.v_line = pg.InfiniteLine(angle=90, movable=False, pen=pg.mkPen("#71717a", width=1, style=Qt.PenStyle.DashLine))
        self.v_line.setVisible(False)
        self.plot_widget.addItem(self.v_line, ignoreBounds=True)
        self._proxy = pg.SignalProxy(self.plot_widget.scene().sigMouseMoved, rateLimit=30, slot=self._on_mouse_moved)

        layout.addWidget(self.plot_widget, 1)

        theme_manager.theme_changed.connect(self.apply_theme)
        self.apply_theme()

    def apply_theme(self):
        p = theme_manager.palette()
        self.plot_widget.setBackground(p.bg_surface_elevated if p.is_dark else p.bg_surface)
        self.header_label.setStyleSheet(f"color: {p.text_secondary}; font-weight: 600; font-size: 12px;")
        self.hover_label.setStyleSheet(f"color: {p.text_muted}; font-size: 11px; margin-right: 8px;")
        self.live_val_label.setStyleSheet(f"color: {self.line_color}; font-size: 13px; font-weight: 700;")
        for axis_name in ("left", "bottom"):
            ax = self.plot_widget.getAxis(axis_name)
            ax.setPen(pg.mkPen(p.border_subtle))
            ax.setTextPen(pg.mkPen(p.text_muted))

    def _on_mouse_moved(self, evt):
        pos = evt[0]
        vb = self.plot_widget.getPlotItem().vb
        if vb.sceneBoundingRect().contains(pos):
            mouse_point = vb.mapSceneToView(pos)
            x_val = int(round(mouse_point.x()))
            idx = x_val + (self.max_points - 1)
            if 0 <= idx < len(self.data_buffer):
                val = self.data_buffer[idx]
                self.v_line.setPos(x_val)
                self.v_line.setVisible(True)
                sec_lbl = "Now" if x_val == 0 else f"{x_val}s"
                self.hover_label.setText(f"[{sec_lbl}: {val:.1f}{self.y_unit}]")
                return
        self.v_line.setVisible(False)
        self.hover_label.setText("")

    def push_value(self, value: float):
        """Append a new data point and refresh graph curve."""
        self.data_buffer.append(float(value))
        self.curve.setData(self.x_axis_values, list(self.data_buffer))
        self.live_val_label.setText(f"{value:.1f}{self.y_unit}")

        if not self.fixed_range_y:
            max_val = max(self.data_buffer)
            target_max = max(10.0, max_val * 1.25)
            self.plot_widget.setYRange(0, target_max, padding=0.05)


class MultiLineGraphWidget(CardWidget):
    """Real-time multi-line throughput graph (bytes/sec) with dynamic unit axis and gradient fills."""

    def __init__(
        self,
        title: str = "",
        max_points: int = 60,
        labels: List[str] = None,
        colors: List[str] = None,
        parent=None,
    ):
        super().__init__(parent)
        self.max_points = max_points
        self.labels = labels or ["Line 1", "Line 2"]
        self.colors = colors or ["#0078d4", "#10b981"]

        self.buffers = [deque([0.0] * max_points, maxlen=max_points) for _ in self.labels]
        self.x_axis_values = list(range(-max_points + 1, 1))

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 12, 16, 12)
        layout.setSpacing(8)

        # Header Bar with inline color legend
        header = QHBoxLayout()
        self.header_label = CaptionLabel(title or "Throughput")
        header.addWidget(self.header_label)
        header.addStretch()

        self.hover_label = CaptionLabel("")
        self.hover_label.setFont(make_mono_font(9))
        header.addWidget(self.hover_label)

        self._legend_labels: List[CaptionLabel] = []
        for label, color in zip(self.labels, self.colors):
            leg = CaptionLabel(f"● {label}")
            leg.setStyleSheet(f"color: {color}; font-size: 11px; font-weight: 600; margin-left: 8px;")
            self._legend_labels.append(leg)
            header.addWidget(leg)
        layout.addLayout(header)

        speed_axis = _SpeedAxisItem(orientation="left")
        time_axis = _TimeAxisItem(orientation="bottom")
        self.plot_widget = pg.PlotWidget(axisItems={"left": speed_axis, "bottom": time_axis})
        self.plot_widget.showGrid(x=True, y=True, alpha=0.09)
        self.plot_widget.setMouseEnabled(x=False, y=False)
        self.plot_widget.setMenuEnabled(False)
        self.plot_widget.hideButtons()
        self.plot_widget.setStyleSheet("border: none; background: transparent;")

        self.plot_widget.getAxis("bottom").setTicks([[(-59, "-60s"), (-30, "-30s"), (0, "Now")]])
        self.plot_widget.getAxis("left").setWidth(72)

        self.curves = []
        for i, (label, color) in enumerate(zip(self.labels, self.colors)):
            pen = pg.mkPen(color=color, width=2.2)
            fill_c = QColor(color)
            fill_c.setAlpha(35)
            curve = self.plot_widget.plot(
                self.x_axis_values,
                list(self.buffers[i]),
                pen=pen,
                fillLevel=0,
                fillBrush=pg.mkBrush(fill_c),
                name=label,
            )
            self.curves.append(curve)

        self.v_line = pg.InfiniteLine(angle=90, movable=False, pen=pg.mkPen("#71717a", width=1, style=Qt.PenStyle.DashLine))
        self.v_line.setVisible(False)
        self.plot_widget.addItem(self.v_line, ignoreBounds=True)
        self._proxy = pg.SignalProxy(self.plot_widget.scene().sigMouseMoved, rateLimit=30, slot=self._on_mouse_moved)

        layout.addWidget(self.plot_widget, 1)

        theme_manager.theme_changed.connect(self.apply_theme)
        self.apply_theme()

    def apply_theme(self):
        p = theme_manager.palette()
        self.plot_widget.setBackground(p.bg_surface_elevated if p.is_dark else p.bg_surface)
        self.header_label.setStyleSheet(f"color: {p.text_secondary}; font-weight: 600; font-size: 12px;")
        self.hover_label.setStyleSheet(f"color: {p.text_muted}; font-size: 11px; margin-right: 6px;")
        for axis_name in ("left", "bottom"):
            ax = self.plot_widget.getAxis(axis_name)
            ax.setPen(pg.mkPen(p.border_subtle))
            ax.setTextPen(pg.mkPen(p.text_muted))

    def _on_mouse_moved(self, evt):
        pos = evt[0]
        vb = self.plot_widget.getPlotItem().vb
        if vb.sceneBoundingRect().contains(pos):
            mouse_point = vb.mapSceneToView(pos)
            x_val = int(round(mouse_point.x()))
            idx = x_val + (self.max_points - 1)
            if 0 <= idx < self.max_points:
                parts = [f"{self.labels[i].split()[0]}: {format_speed(self.buffers[i][idx])}" for i in range(len(self.buffers))]
                self.v_line.setPos(x_val)
                self.v_line.setVisible(True)
                self.hover_label.setText("  |  ".join(parts))
                return
        self.v_line.setVisible(False)
        self.hover_label.setText("")

    def push_values(self, values: List[float]):
        """Push raw bytes/sec values for each line."""
        all_max = 1024.0
        for i, val in enumerate(values):
            if i < len(self.buffers):
                self.buffers[i].append(float(val))
                self.curves[i].setData(self.x_axis_values, list(self.buffers[i]))
                all_max = max(all_max, max(self.buffers[i]))

        self.plot_widget.setYRange(0, all_max * 1.25, padding=0.04)
