"""Performance Tab displaying real-time graphs, per-core CPU, memory composition, disk partitions, and network stats."""
from typing import List, Tuple
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor, QPainter, QPainterPath
from PyQt6.QtWidgets import (
    QWidget,
    QHBoxLayout,
    QVBoxLayout,
    QGridLayout,
    QStackedWidget,
    QFrame,
    QProgressBar,
)
from qfluentwidgets import (
    TitleLabel,
    CaptionLabel,
    BodyLabel,
    CardWidget,
    SegmentedWidget,
    FluentIcon,
    SmoothScrollArea,
)

from ..theme import theme_manager, make_mono_font
from ..widgets.live_graph import LiveGraphWidget, MultiLineGraphWidget
from ..widgets.stat_card import StatCard
from ...models.metrics import SystemSnapshot, DiskPartitionInfo
from ...utils.formatters import (
    format_bytes,
    format_speed,
    format_uptime,
    format_freq,
    format_percent,
)


class _InfoTile:
    """Theme-aware metric label-value pair inside a spec grid."""

    def __init__(self, grid: QGridLayout, row: int, col: int, title: str, default_val: str = "--"):
        container = QFrame()
        container.setStyleSheet("background: transparent;")
        layout = QVBoxLayout(container)
        layout.setContentsMargins(6, 4, 6, 4)
        layout.setSpacing(2)

        self.title_lbl = CaptionLabel(title)
        layout.addWidget(self.title_lbl)

        self.val_lbl = BodyLabel(default_val)
        self.val_lbl.setFont(make_mono_font(11, bold=True))
        layout.addWidget(self.val_lbl)

        grid.addWidget(container, row, col)
        self.apply_theme()

    def apply_theme(self):
        p = theme_manager.palette()
        self.title_lbl.setStyleSheet(f"color: {p.text_muted}; font-size: 11px;")
        self.val_lbl.setStyleSheet(f"color: {p.text_primary}; font-size: 14px; font-weight: 600;")

    def set_text(self, text: str):
        self.val_lbl.setText(text)


class _MemoryCompositionBar(QWidget):
    """Stacked horizontal bar visualizing In Use, Cached, Buffers, and Free RAM."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(14)
        self._segments: List[Tuple[float, str]] = []

    def set_segments(self, used: int, cached: int, buffers: int, total: int):
        if total <= 0:
            self._segments = []
        else:
            # Clamp to avoid exceeding 100% if OS reports overlapping metrics
            u = max(0.0, min(1.0, used / total))
            c = max(0.0, min(1.0 - u, cached / total))
            b = max(0.0, min(1.0 - u - c, buffers / total))
            f = max(0.0, 1.0 - u - c - b)
            self._segments = [
                (u, "#8b5cf6"),
                (c, "#3b82f6"),
                (b, "#14b8a6"),
                (f, theme_manager.palette().border_subtle),
            ]
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        w = self.width()
        h = self.height()
        r = h / 2.0

        # Background track
        p = theme_manager.palette()
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(p.border_subtle))
        painter.drawRoundedRect(0, 0, w, h, r, r)

        if not self._segments:
            return

        # Clip to rounded track so segments join seamlessly
        track_path = QPainterPath()
        track_path.addRoundedRect(0, 0, w, h, r, r)
        painter.setClipPath(track_path)

        x = 0.0
        for ratio, color_hex in self._segments:
            seg_w = ratio * w
            if seg_w < 1.0:
                continue
            painter.setBrush(QColor(color_hex))
            painter.drawRect(int(round(x)), 0, max(2, int(round(seg_w))), h)
            x += seg_w


class _CoreGridWidget(CardWidget):
    """Grid of per-core CPU utilization bars."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._layout = QGridLayout(self)
        self._layout.setContentsMargins(16, 14, 16, 14)
        self._layout.setHorizontalSpacing(16)
        self._layout.setVerticalSpacing(10)
        self._core_items: List[Tuple[CaptionLabel, QProgressBar, CaptionLabel]] = []

    def update_cores(self, core_percents: List[float]):
        if len(core_percents) != len(self._core_items):
            self._rebuild_grid(len(core_percents))

        p = theme_manager.palette()
        for i, pct in enumerate(core_percents):
            name_lbl, bar, pct_lbl = self._core_items[i]
            bar.setValue(int(round(pct)))
            pct_lbl.setText(f"{pct:.0f}%")
            color = "#ef4444" if pct >= 85 else ("#f59e0b" if pct >= 60 else "#3b82f6")
            bar.setStyleSheet(
                f"QProgressBar {{ background-color: {p.border_subtle}; border: none; border-radius: 4px; height: 8px; }}"
                f"QProgressBar::chunk {{ background-color: {color}; border-radius: 4px; }}"
            )

    def _rebuild_grid(self, count: int):
        while self._layout.count():
            item = self._layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        self._core_items.clear()

        cols = 2 if count <= 8 else (3 if count <= 18 else 4)
        p = theme_manager.palette()
        for i in range(count):
            cell = QWidget()
            cell_layout = QVBoxLayout(cell)
            cell_layout.setContentsMargins(0, 0, 0, 0)
            cell_layout.setSpacing(4)

            top = QHBoxLayout()
            name_lbl = CaptionLabel(f"Core {i}")
            name_lbl.setStyleSheet(f"color: {p.text_secondary}; font-size: 11px; font-weight: 600;")
            pct_lbl = CaptionLabel("0%")
            pct_lbl.setFont(make_mono_font(9, bold=True))
            pct_lbl.setStyleSheet(f"color: {p.text_primary}; font-size: 11px;")
            top.addWidget(name_lbl)
            top.addStretch()
            top.addWidget(pct_lbl)
            cell_layout.addLayout(top)

            bar = QProgressBar()
            bar.setRange(0, 100)
            bar.setTextVisible(False)
            bar.setFixedHeight(8)
            cell_layout.addWidget(bar)

            self._core_items.append((name_lbl, bar, pct_lbl))
            self._layout.addWidget(cell, i // cols, i % cols)

    def apply_theme(self):
        p = theme_manager.palette()
        for name_lbl, _, pct_lbl in self._core_items:
            name_lbl.setStyleSheet(f"color: {p.text_secondary}; font-size: 11px; font-weight: 600;")
            pct_lbl.setStyleSheet(f"color: {p.text_primary}; font-size: 11px;")


class PerformanceTab(QWidget):
    """Windows 11-style Performance Tab with live graphs and rich system specs."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._tiles: List[_InfoTile] = []
        self._page_titles: List[TitleLabel] = []
        self._page_subtitles: List[CaptionLabel] = []
        self._partition_rows: List[Tuple[CaptionLabel, CaptionLabel, QProgressBar]] = []

        main_layout = QHBoxLayout(self)
        main_layout.setContentsMargins(20, 20, 20, 20)
        main_layout.setSpacing(18)

        # ----------------- Left Sidebar -----------------
        sidebar_frame = QFrame()
        sidebar_frame.setFixedWidth(285)
        sidebar_frame.setStyleSheet("background: transparent;")
        sidebar_layout = QVBoxLayout(sidebar_frame)
        sidebar_layout.setContentsMargins(0, 0, 0, 0)
        sidebar_layout.setSpacing(10)

        self.cards = {
            "cpu": StatCard("cpu", "CPU", "Utilization", accent_color="#3b82f6", fixed_range_y=(0, 100), icon=FluentIcon.SPEED_HIGH),
            "memory": StatCard("memory", "Memory", "In use", accent_color="#8b5cf6", fixed_range_y=(0, 100), icon=FluentIcon.PIE_SINGLE),
            "disk": StatCard("disk", "Disk", "I/O", accent_color="#10b981", fixed_range_y=None, icon=FluentIcon.SAVE),
            "network": StatCard("network", "Network", "Throughput", accent_color="#f59e0b", fixed_range_y=None, icon=FluentIcon.WIFI),
        }

        for card in self.cards.values():
            card.card_clicked.connect(self._on_card_clicked)
            sidebar_layout.addWidget(card)

        sidebar_layout.addStretch()
        main_layout.addWidget(sidebar_frame)

        # ----------------- Right Content Area -----------------
        self.stack = QStackedWidget()
        self.stack.setStyleSheet("background: transparent;")
        main_layout.addWidget(self.stack, 1)

        self.cpu_page = self._build_cpu_page()
        self.stack.addWidget(self.cpu_page)

        self.mem_page = self._build_memory_page()
        self.stack.addWidget(self.mem_page)

        self.disk_page = self._build_disk_page()
        self.stack.addWidget(self.disk_page)

        self.net_page = self._build_network_page()
        self.stack.addWidget(self.net_page)

        self.cards["cpu"].set_active(True)
        self.current_page_id = "cpu"

        theme_manager.theme_changed.connect(self._apply_theme)
        self._apply_theme()

    # ----------------- Page Builders -----------------

    def _make_hero_header(self, title: str, subtitle: str, accent: str) -> Tuple[QHBoxLayout, TitleLabel, CaptionLabel, BodyLabel]:
        header = QHBoxLayout()
        left = QVBoxLayout()
        left.setSpacing(2)

        t_lbl = TitleLabel(title)
        self._page_titles.append(t_lbl)
        left.addWidget(t_lbl)

        sub_lbl = CaptionLabel(subtitle)
        self._page_subtitles.append(sub_lbl)
        left.addWidget(sub_lbl)

        header.addLayout(left, 1)

        hero_val = BodyLabel("--")
        hero_val.setFont(make_mono_font(20, bold=True))
        hero_val.setStyleSheet(f"font-size: 26px; font-weight: 700; color: {accent};")
        hero_val.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        header.addWidget(hero_val)
        return header, t_lbl, sub_lbl, hero_val

    def _build_cpu_page(self) -> QWidget:
        page = QWidget()
        page.setStyleSheet("background: transparent;")
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)

        header, self.cpu_title_lbl, self.cpu_model_lbl, self.cpu_hero_lbl = self._make_hero_header(
            "CPU", "Detecting processor...", "#3b82f6"
        )
        layout.addLayout(header)

        # Toggle between Overall Graph and Per-Core Grid
        ctrl_row = QHBoxLayout()
        self.cpu_view_seg = SegmentedWidget()
        self.cpu_view_seg.addItem("overall", "Overall Utilization")
        self.cpu_view_seg.addItem("cores", "Logical Cores")
        self.cpu_view_seg.setCurrentItem("overall")
        self.cpu_view_seg.currentItemChanged.connect(self._on_cpu_view_changed)
        ctrl_row.addWidget(self.cpu_view_seg)
        ctrl_row.addStretch()
        layout.addLayout(ctrl_row)

        self.cpu_view_stack = QStackedWidget()
        self.cpu_graph = LiveGraphWidget(
            title="% Utilization (Last 60 Seconds)",
            fixed_range_y=(0, 100),
            line_color="#3b82f6",
        )
        self.cpu_view_stack.addWidget(self.cpu_graph)

        self.core_grid = _CoreGridWidget()
        core_scroll = SmoothScrollArea()
        core_scroll.setWidgetResizable(True)
        core_scroll.setStyleSheet("border: none; background: transparent;")
        core_scroll.setWidget(self.core_grid)
        self.cpu_view_stack.addWidget(core_scroll)

        layout.addWidget(self.cpu_view_stack, 1)

        # Spec Grid
        grid_card = CardWidget()
        grid = QGridLayout(grid_card)
        grid.setContentsMargins(16, 12, 16, 12)
        grid.setHorizontalSpacing(24)
        grid.setVerticalSpacing(10)

        self.cpu_util_val = _InfoTile(grid, 0, 0, "Utilization")
        self.cpu_speed_val = _InfoTile(grid, 0, 1, "Speed")
        self.cpu_processes_val = _InfoTile(grid, 0, 2, "Processes")
        self.cpu_threads_val = _InfoTile(grid, 1, 0, "Threads")
        self.cpu_uptime_val = _InfoTile(grid, 1, 1, "Up time")
        self.cpu_cores_val = _InfoTile(grid, 1, 2, "Cores / Threads")
        self._tiles.extend([
            self.cpu_util_val, self.cpu_speed_val, self.cpu_processes_val,
            self.cpu_threads_val, self.cpu_uptime_val, self.cpu_cores_val,
        ])

        layout.addWidget(grid_card)
        return page

    def _on_cpu_view_changed(self, key: str):
        self.cpu_view_stack.setCurrentIndex(0 if key == "overall" else 1)

    def _build_memory_page(self) -> QWidget:
        page = QWidget()
        page.setStyleSheet("background: transparent;")
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)

        header, self.mem_title_lbl, self.mem_capacity_lbl, self.mem_hero_lbl = self._make_hero_header(
            "Memory", "-- / -- GB", "#8b5cf6"
        )
        layout.addLayout(header)

        self.mem_graph = LiveGraphWidget(
            title="Memory Usage (Last 60 Seconds)",
            fixed_range_y=(0, 100),
            line_color="#8b5cf6",
        )
        layout.addWidget(self.mem_graph, 1)

        # Memory Composition Card
        comp_card = CardWidget()
        comp_layout = QVBoxLayout(comp_card)
        comp_layout.setContentsMargins(16, 12, 16, 12)
        comp_layout.setSpacing(8)

        comp_header = QHBoxLayout()
        self.mem_comp_title = CaptionLabel("Memory Composition")
        comp_header.addWidget(self.mem_comp_title)
        comp_header.addStretch()
        self.mem_comp_legend = CaptionLabel("● In Use   ● Cached   ● Buffers")
        comp_header.addWidget(self.mem_comp_legend)
        comp_layout.addLayout(comp_header)

        self.mem_comp_bar = _MemoryCompositionBar()
        comp_layout.addWidget(self.mem_comp_bar)
        layout.addWidget(comp_card)

        grid_card = CardWidget()
        grid = QGridLayout(grid_card)
        grid.setContentsMargins(16, 12, 16, 12)
        grid.setHorizontalSpacing(24)
        grid.setVerticalSpacing(10)

        self.mem_in_use_val = _InfoTile(grid, 0, 0, "In use")
        self.mem_available_val = _InfoTile(grid, 0, 1, "Available")
        self.mem_cached_val = _InfoTile(grid, 0, 2, "Cached")
        self.mem_buffers_val = _InfoTile(grid, 1, 0, "Buffers")
        self.mem_swap_val = _InfoTile(grid, 1, 1, "Swap in use")
        self.mem_total_val = _InfoTile(grid, 1, 2, "Total RAM")
        self._tiles.extend([
            self.mem_in_use_val, self.mem_available_val, self.mem_cached_val,
            self.mem_buffers_val, self.mem_swap_val, self.mem_total_val,
        ])

        layout.addWidget(grid_card)
        return page

    def _build_disk_page(self) -> QWidget:
        page = QWidget()
        page.setStyleSheet("background: transparent;")
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)

        header, _, self.disk_subtitle_lbl, self.disk_hero_lbl = self._make_hero_header(
            "Disk I/O", "Storage throughput & mounted partitions", "#10b981"
        )
        layout.addLayout(header)

        self.disk_graph = MultiLineGraphWidget(
            title="Disk Throughput (Last 60 Seconds)",
            labels=["Read Speed", "Write Speed"],
            colors=["#3b82f6", "#10b981"],
        )
        layout.addWidget(self.disk_graph, 1)

        # Partitions Card
        self.partitions_card = CardWidget()
        self.partitions_layout = QVBoxLayout(self.partitions_card)
        self.partitions_layout.setContentsMargins(16, 12, 16, 12)
        self.partitions_layout.setSpacing(8)
        self.part_header_lbl = CaptionLabel("Mounted Partitions")
        self.partitions_layout.addWidget(self.part_header_lbl)
        layout.addWidget(self.partitions_card)

        grid_card = CardWidget()
        grid = QGridLayout(grid_card)
        grid.setContentsMargins(16, 12, 16, 12)
        grid.setHorizontalSpacing(24)
        grid.setVerticalSpacing(10)

        self.disk_read_val = _InfoTile(grid, 0, 0, "Read Speed")
        self.disk_write_val = _InfoTile(grid, 0, 1, "Write Speed")
        self.disk_part_summary = _InfoTile(grid, 0, 2, "Primary Partition (/)")
        self._tiles.extend([self.disk_read_val, self.disk_write_val, self.disk_part_summary])

        layout.addWidget(grid_card)
        return page

    def _build_network_page(self) -> QWidget:
        page = QWidget()
        page.setStyleSheet("background: transparent;")
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)

        header, _, self.net_iface_lbl, self.net_hero_lbl = self._make_hero_header(
            "Network", "Active interface: --", "#f59e0b"
        )
        layout.addLayout(header)

        self.net_graph = MultiLineGraphWidget(
            title="Network Throughput (Last 60 Seconds)",
            labels=["Send (Upload)", "Receive (Download)"],
            colors=["#f59e0b", "#10b981"],
        )
        layout.addWidget(self.net_graph, 1)

        grid_card = CardWidget()
        grid = QGridLayout(grid_card)
        grid.setContentsMargins(16, 12, 16, 12)
        grid.setHorizontalSpacing(24)
        grid.setVerticalSpacing(10)

        self.net_send_val = _InfoTile(grid, 0, 0, "↑ Send Speed")
        self.net_recv_val = _InfoTile(grid, 0, 1, "↓ Receive Speed")
        self.net_iface_val = _InfoTile(grid, 0, 2, "Primary Interface")
        self._tiles.extend([self.net_send_val, self.net_recv_val, self.net_iface_val])

        layout.addWidget(grid_card)
        return page

    def _apply_theme(self):
        p = theme_manager.palette()
        for lbl in self._page_titles:
            lbl.setStyleSheet(f"font-size: 24px; font-weight: 700; color: {p.text_primary};")
        for lbl in self._page_subtitles:
            lbl.setStyleSheet(f"font-size: 12px; color: {p.text_secondary};")
        for tile in self._tiles:
            tile.apply_theme()
        self.core_grid.apply_theme()
        self.mem_comp_title.setStyleSheet(f"color: {p.text_secondary}; font-size: 12px; font-weight: 600;")
        self.mem_comp_legend.setStyleSheet(f"color: {p.text_muted}; font-size: 11px;")
        self.part_header_lbl.setStyleSheet(f"color: {p.text_secondary}; font-size: 12px; font-weight: 600;")

    # ----------------- Interaction & Updates -----------------

    def _on_card_clicked(self, card_id: str):
        self.current_page_id = card_id
        for cid, card in self.cards.items():
            card.set_active(cid == card_id)

        index_map = {"cpu": 0, "memory": 1, "disk": 2, "network": 3}
        self.stack.setCurrentIndex(index_map.get(card_id, 0))

    def _update_partitions_ui(self, partitions: List[DiskPartitionInfo]):
        top_parts = partitions[:4]
        p = theme_manager.palette()
        if len(top_parts) != len(self._partition_rows):
            while self.partitions_layout.count() > 1:
                item = self.partitions_layout.takeAt(1)
                if item.widget():
                    item.widget().deleteLater()
            self._partition_rows.clear()

            for part in top_parts:
                row_w = QWidget()
                row_l = QVBoxLayout(row_w)
                row_l.setContentsMargins(0, 2, 0, 2)
                row_l.setSpacing(3)

                top_h = QHBoxLayout()
                mount_lbl = CaptionLabel(f"{part.mountpoint}  ({part.fstype})")
                mount_lbl.setStyleSheet(f"color: {p.text_primary}; font-size: 12px; font-weight: 600;")
                usage_lbl = CaptionLabel("--")
                usage_lbl.setFont(make_mono_font(9))
                usage_lbl.setStyleSheet(f"color: {p.text_secondary}; font-size: 11px;")
                top_h.addWidget(mount_lbl)
                top_h.addStretch()
                top_h.addWidget(usage_lbl)
                row_l.addLayout(top_h)

                bar = QProgressBar()
                bar.setRange(0, 100)
                bar.setTextVisible(False)
                bar.setFixedHeight(6)
                row_l.addWidget(bar)

                self.partitions_layout.addWidget(row_w)
                self._partition_rows.append((mount_lbl, usage_lbl, bar))

        for i, part in enumerate(top_parts):
            mount_lbl, usage_lbl, bar = self._partition_rows[i]
            mount_lbl.setText(f"{part.mountpoint}  ({part.fstype})")
            mount_lbl.setStyleSheet(f"color: {p.text_primary}; font-size: 12px; font-weight: 600;")
            usage_lbl.setText(f"{format_bytes(part.used)} / {format_bytes(part.total)} ({part.percent:.0f}%)")
            usage_lbl.setStyleSheet(f"color: {p.text_secondary}; font-size: 11px;")
            bar.setValue(int(round(part.percent)))
            chunk_color = "#ef4444" if part.percent >= 90 else ("#f59e0b" if part.percent >= 75 else "#10b981")
            bar.setStyleSheet(
                f"QProgressBar {{ background-color: {p.border_subtle}; border: none; border-radius: 3px; height: 6px; }}"
                f"QProgressBar::chunk {{ background-color: {chunk_color}; border-radius: 3px; }}"
            )

    def update_snapshot(self, snapshot: SystemSnapshot):
        """Called whenever the background MetricsCollector emits a new snapshot."""
        cpu = snapshot.cpu
        self.cards["cpu"].update_data(
            val_text=format_percent(cpu.overall_percent),
            graph_val=cpu.overall_percent,
            secondary_text=format_freq(cpu.current_freq_mhz),
        )

        mem = snapshot.memory
        mem_used_gb = format_bytes(mem.used)
        mem_total_gb = format_bytes(mem.total)
        self.cards["memory"].update_data(
            val_text=format_percent(mem.percent, 1),
            graph_val=mem.percent,
            subtitle=f"{mem_total_gb}",
            secondary_text=f"{mem_used_gb}",
        )

        disk = snapshot.disk
        total_disk_speed = disk.read_bytes_sec + disk.write_bytes_sec
        self.cards["disk"].update_data(
            val_text=format_speed(total_disk_speed),
            graph_val=total_disk_speed / 1024.0,
            subtitle="I/O",
            secondary_text=f"R {format_speed(disk.read_bytes_sec)}",
        )

        net = snapshot.network
        total_net_speed = net.bytes_sent_sec + net.bytes_recv_sec
        self.cards["network"].update_data(
            val_text=format_speed(total_net_speed),
            graph_val=total_net_speed / 1024.0,
            subtitle=net.primary_interface or "Throughput",
            secondary_text=f"↓ {format_speed(net.bytes_recv_sec)}",
        )

        # Graphs (MultiLineGraphWidget expects raw bytes/sec)
        self.cpu_graph.push_value(cpu.overall_percent)
        if cpu.core_percents:
            self.core_grid.update_cores(cpu.core_percents)

        self.mem_graph.push_value(mem.percent)
        self.mem_comp_bar.set_segments(mem.used, mem.cached, mem.buffers, mem.total)

        self.disk_graph.push_values([disk.read_bytes_sec, disk.write_bytes_sec])
        self.net_graph.push_values([net.bytes_sent_sec, net.bytes_recv_sec])

        # Hero & Spec Grids
        self.cpu_model_lbl.setText(cpu.cpu_model_name)
        self.cpu_hero_lbl.setText(format_percent(cpu.overall_percent))
        self.cpu_util_val.set_text(format_percent(cpu.overall_percent))
        self.cpu_speed_val.set_text(format_freq(cpu.current_freq_mhz))
        self.cpu_processes_val.set_text(str(cpu.process_count))
        self.cpu_threads_val.set_text(str(cpu.thread_count))
        self.cpu_uptime_val.set_text(format_uptime(cpu.uptime_seconds))
        self.cpu_cores_val.set_text(f"{cpu.total_physical_cores}C / {cpu.total_logical_cores}T")

        self.mem_capacity_lbl.setText(f"{mem_used_gb} / {mem_total_gb}")
        self.mem_hero_lbl.setText(format_percent(mem.percent))
        self.mem_in_use_val.set_text(f"{mem_used_gb} ({format_percent(mem.percent)})")
        self.mem_available_val.set_text(format_bytes(mem.available))
        self.mem_cached_val.set_text(format_bytes(mem.cached))
        self.mem_buffers_val.set_text(format_bytes(mem.buffers))
        self.mem_swap_val.set_text(f"{format_bytes(mem.swap_used)} / {format_bytes(mem.swap_total)}")
        self.mem_total_val.set_text(mem_total_gb)

        self.disk_hero_lbl.setText(format_speed(total_disk_speed))
        self.disk_read_val.set_text(format_speed(disk.read_bytes_sec))
        self.disk_write_val.set_text(format_speed(disk.write_bytes_sec))
        if disk.partitions:
            self._update_partitions_ui(disk.partitions)
            root_p = next((p for p in disk.partitions if p.mountpoint == "/"), disk.partitions[0])
            self.disk_part_summary.set_text(f"{format_bytes(root_p.used)} / {format_bytes(root_p.total)} ({root_p.percent}%)")

        self.net_iface_lbl.setText(f"Active interface: {net.primary_interface}")
        self.net_hero_lbl.setText(format_speed(total_net_speed))
        self.net_send_val.set_text(format_speed(net.bytes_sent_sec))
        self.net_recv_val.set_text(format_speed(net.bytes_recv_sec))
        self.net_iface_val.set_text(net.primary_interface or "--")
