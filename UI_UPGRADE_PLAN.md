# 🎨 LinTask Manager — Báo Cáo Rà Soát Chi Tiết & Kế Hoạch Nâng Cấp Giao Diện (UI/UX Upgrade Blueprint)

> **Mục tiêu:** Rà soát toàn diện từng thành phần giao diện hiện tại của **LinTask Manager** (PyQt6 + `qfluentwidgets` + `pyqtgraph`) và đề xuất bản thiết kế nâng cấp chi tiết theo từng màn hình, từng widget, nhằm đưa trải nghiệm thị giác và tương tác lên tầm **modern desktop dashboard** (tương đương Windows 11 Task Manager / macOS Activity Monitor / Mission Center).

---

## 📋 Mục Lục

1. [Tổng Quan Đánh Giá Hiện Trạng (UI/UX Audit)](#1-tổng-quan-đánh-giá-hiện-trạng-uiux-audit)
2. [Nâng Cấp Hệ Thống Design System & Theme Engine](#2-nâng-cấp-hệ-thống-design-system--theme-engine)
3. [Nâng Cấp Shell Cửa Sổ Chính (`MainWindow` & Navigation)](#3-nâng-cấp-shell-cửa-sổ-chính-mainwindow--navigation)
4. [Nâng Cấp Widget Biểu Đồ & Thẻ Chỉ Số (`live_graph.py`, `stat_card.py`)](#4-nâng-cấp-widget-biểu-đồ--thẻ-chỉ-số-live_graphpy-stat_cardpy)
5. [Rà Soát & Nâng Cấp Chi Tiết Từng Tab](#5-rà-soát--nâng-cấp-chi-tiết-từng-tab)
   - [5.1. Performance Tab (`performance_tab.py`)](#51-performance-tab-performance_tabpy)
   - [5.2. Processes Tab (`processes_tab.py`, `process_model.py`)](#52-processes-tab-processes_tabpy-process_modelpy)
   - [5.3. Startup Apps Tab (`startup_tab.py`)](#53-startup-apps-tab-startup_tabpy)
   - [5.4. Services Tab (`services_tab.py`, `service_model.py`)](#54-services-tab-services_tabpy-service_modelpy)
   - [5.5. Settings Tab (`settings_tab.py`)](#55-settings-tab-settings_tabpy)
6. [Lộ Trình Triển Khai Theo Giai Đoạn (Phased Roadmap)](#6-lộ-trình-triển-khai-theo-giai-đoạn-phased-roadmap)

---

## 1. Tổng Quan Đánh Giá Hiện Trạng (UI/UX Audit)

Dù ứng dụng đã chuyển sang `FluentWindow` của `qfluentwidgets` và dùng `pyqtgraph`, giao diện hiện tại vẫn chưa tạo được cảm giác **"wow"** vì 6 nguyên nhân cốt lõi sau:

| Vấn đề | Biểu hiện thực tế trong code | Tác động đến trải nghiệm |
| :--- | :--- | :--- |
| **1. Hardcode màu Dark Mode** | Màu `#f4f4f5`, `#a1a1aa`, `#202023`, `#27272a` bị gắn cứng trong `setStyleSheet()` ở hầu hết các file UI và `pg.setConfigOption("background", "#202023")`. | Chuyển sang **Light Theme** trong `SettingsTab` làm chữ trắng trên nền trắng (không đọc được), biểu đồ vẫn đen sì. |
| **2. Nền Sparkline bị lộ khối vuông** | `MiniSparklineWidget` dùng `pg.PlotWidget` với nền global `#202023`, trong khi `StatCard` khi active có nền `#2d2d30` và hover `#27272a`. | Thấy rõ một hình chữ nhật màu tối hơn nằm lọt thỏm bên trong card khi hover hoặc chọn card. |
| **3. Lãng phí dữ liệu đã thu thập** | `SystemSnapshot` (`lintask/models/metrics.py`) đã thu thập sẵn `core_percents`, `cached`, `buffers`, `swap_used/total`, toàn bộ `partitions`, `primary_interface` và `interfaces`, nhưng UI **chưa hiển thị** phần lớn các thông số này. | Trang Performance trông trống trải, thiếu chiều sâu thông tin (đặc biệt ở Disk và Network). |
| **4. Biểu đồ phẳng, thiếu chiều sâu** | `LiveGraphWidget` dùng fill màu phẳng (`#0078d420`), `MultiLineGraphWidget` không có fill, trục Y Disk/Network hiển thị số thô theo KB/s không có đơn vị, không có tooltip khi rê chuột. | Biểu đồ nhìn giống đồ thị debug kỹ thuật hơn là dashboard hiện đại. |
| **5. Bảng dữ liệu thiếu tinh tế & bị giật** | `ProcessTableModel.update_processes()` gọi `beginResetModel()` mỗi giây; heatmap dùng màu nền ô phẳng; `ServicesTab` gọi `scan_services()` đồng bộ trên UI thread. | Mất dòng đang chọn mỗi giây khi xem Processes, khựng UI khi tải Services, chưa có status pill / progress bar nội tuyến. |
| **6. Font số bị nhảy & thiếu tính nhất quán** | `app.py` dùng `QFont("Inter, Ubuntu, Segoe UI, sans-serif", 10)` (Qt không parse chuỗi danh sách font kiểu CSS), số `%` và tốc độ không dùng font tabular/monospace. | Các con số thay đổi mỗi giây bị rung ngang, bo góc lúc `5px`, lúc `6px`, chưa có file Design Tokens chung. |

---

## 2. Nâng Cấp Hệ Thống Design System & Theme Engine

### 2.1. Tạo module `lintask/ui/theme.py` (Single Source of Truth)
Thay vì viết chuỗi hex rải rác trong 8+ file, tập trung toàn bộ màu sắc, spacing, radius và typography vào một module duy nhất hỗ trợ cả **Dark** và **Light** mode:

- **Semantic Color Tokens (Dark / Light):**
  - `bg_canvas`: `#18181b` (Dark) / `#f4f4f5` (Light)
  - `bg_surface`: `#202024` (Dark) / `#ffffff` (Light)
  - `bg_surface_elevated`: `#27272c` (Dark) / `#fafafa` (Light)
  - `bg_surface_hover`: `#2e2e34` (Dark) / `#f0f0f3` (Light)
  - `border_subtle`: `#2e2e36` (Dark) / `#e4e4e7` (Light)
  - `border_active`: `#3f3f48` (Dark) / `#d4d4d8` (Light)
  - `text_primary`: `#f4f4f5` (Dark) / `#18181b` (Light)
  - `text_secondary`: `#a1a1aa` (Dark) / `#52525b` (Light)
  - `text_muted`: `#71717a` (Dark) / `#a1a1aa` (Light)
- **Domain Accent Palette:**
  - `CPU`: `#3b82f6` (Electric Blue) / `#0078d4`
  - `Memory`: `#8b5cf6` (Violet)
  - `Disk`: `#10b981` (Emerald)
  - `Network`: `#f59e0b` (Amber)
  - `Danger / Critical`: `#ef4444` (Crimson)
- **Theme Change Signal (`ThemeManager`):**
  - Khi người dùng đổi Dark/Light hoặc đổi Accent Color ở `SettingsTab`, phát signal `theme_changed` để `LiveGraphWidget`, `StatCard`, `ProcessTableModel`, `ServiceTableModel` và toàn bộ tab tự cập nhật stylesheet và màu vẽ `QPainter`/`pyqtgraph` ngay lập tức mà không cần khởi động lại app.

### 2.2. Chuẩn hóa Typography (`lintask/app.py`)
- Sửa lỗi `QFont("Inter, Ubuntu, Segoe UI, sans-serif", 10)`:
  - Dùng `font.setFamilies(["Inter", "Segoe UI", "Ubuntu", "Cantarell", "Noto Sans"])` để Qt fallback đúng trên mọi distro Linux (Ubuntu, Arch, Fedora).
- **Tabular / Monospace cho số liệu live:**
  - Tạo helper style cho các nhãn số liệu thay đổi liên tục (`%`, `MHz`, `MB/s`, `PID`) dùng font monospace hoặc `font-variant-numeric` / `JetBrains Mono` / `Ubuntu Mono` (hoặc cố định `min-width` + `AlignRight`) để triệt tiêu hiện tượng rung chữ mỗi giây.

### 2.3. Lưu cấu hình người dùng (`QSettings` / `~/.config/lintask/settings.json`)
- Lưu và khôi phục tự động:
  - Kích thước, vị trí cửa sổ, trạng thái thu gọn sidebar.
  - Theme (Dark / Light / System) & Accent color.
  - Tần suất lấy mẫu (`0.5s`, `1.0s`, `2.0s`).
  - Tùy chọn Minimize to Tray & Tab mặc định khi mở app.

---

## 3. Nâng Cấp Shell Cửa Sổ Chính (`MainWindow` & Navigation)

**File liên quan:** `lintask/ui/main_window.py`

1. **Brand Header trong Navigation Sidebar:**
   - Hiển thị logo `assets/icons/lintask.svg` + tên **LinTask** + badge phiên bản `v0.1.0` ở đầu thanh điều hướng khi mở rộng.
2. **Tinh chỉnh `FluentWindow`:**
   - Gọi `setThemeColor(...)` đồng bộ với Accent Color đang chọn.
   - Đặt `navigationInterface.setExpandWidth(210)` cho cân đối, tránh chiếm quá nhiều chiều ngang trên màn hình 1140px.
3. **Thanh Trạng Thái Nhanh (Global Mini Status / Footer Pill):**
   - Thêm một widget nhỏ ở đáy sidebar (hoặc góc phải title bar) hiển thị nhanh `CPU 12% • RAM 48%` để dù đang ở tab Processes hay Services vẫn nắm được tải hệ thống tức thì.
4. **Phím tắt toàn cục (Keyboard Shortcuts):**
   - `Ctrl+1` .. `Ctrl+5`: Chuyển nhanh giữa 5 tab.
   - `Ctrl+F`: Focus ngay vào ô `SearchLineEdit` của tab hiện tại (`Processes`, `Startup`, `Services`).
   - `F5`: Refresh dữ liệu tab hiện tại (`Startup`, `Services`).
   - `Delete`: End Task / Stop service đang chọn (có xác nhận an toàn).

---

## 4. Nâng Cấp Widget Biểu Đồ & Thẻ Chỉ Số (`live_graph.py`, `stat_card.py`)

### 4.1. Nâng cấp `MiniSparklineWidget` (`lintask/ui/widgets/live_graph.py`)
- **Vấn đề hiện tại:** Dùng `pg.PlotWidget` cho 4 sparkline nhỏ 36px gây nặng không cần thiết và bị lỗi nền `#202023` không trong suốt.
- **Đề xuất:** Viết lại `MiniSparklineWidget` bằng **pure `QPainter`** (`QWidget` custom `paintEvent`):
  - Nền **trong suốt 100%** (`WA_TranslucentBackground`), hòa hoàn hảo vào nền `StatCard` ở mọi trạng thái (bình thường, hover, active, light/dark).
  - Vẽ đường cong mượt bằng `QPainterPath` với `QPainter.RenderHint.Antialiasing`.
  - Tô vùng dưới đường cong bằng **`QLinearGradient`** dọc từ `accent_color` (alpha `70`) xuống `0` (alpha `0`).
  - Vẽ thêm **1 điểm phát sáng nhỏ (glowing dot)** ở điểm dữ liệu cuối cùng bên phải để tạo cảm giác "live telemetry".

### 4.2. Nâng cấp `LiveGraphWidget` & `MultiLineGraphWidget` (`lintask/ui/widgets/live_graph.py`)
- **Bọc trong `CardWidget` chuẩn Fluent:** Thay vì để `PlotWidget` có `border: 1px solid #27272a` thô, bọc đồ thị trong một `CardWidget` bo góc `10px` gồm:
  - **Header bar** bên trong card: Tiêu đề bên trái (`% Utilization (Last 60 Seconds)`), giá trị tức thời cỡ lớn hoặc badge legend bên phải.
  - **Canvas đồ thị** nền hòa sắc với card, lưới tọa độ nét đứt siêu mảnh (`Qt.PenStyle.DashLine`, alpha `0.08`).
- **Gradient Area Fill:**
  - Dùng `pg.mkBrush(QLinearGradient(...))` theo tọa độ Y để tạo hiệu ứng đổ bóng gradient mượt dưới đường cong cho cả `LiveGraphWidget` và `MultiLineGraphWidget`.
- **Trục tọa độ thông minh:**
  - Trục X hiển thị mốc thời gian gọn gàng: `-60s`, `-30s`, `Now`.
  - Trục Y của `MultiLineGraphWidget` (Disk / Network) tự động format đơn vị động (`B/s`, `KB/s`, `MB/s`, `GB/s`) thay vì hiển thị số `KB/s` thô không đơn vị.
- **Interactive Crosshair & Hover Tooltip:**
  - Bật `SignalProxy` theo dõi chuột (`sigMouseMoved`) trên `PlotWidget` để hiển thị đường gióng dọc mảnh + badge giá trị tại giây tương ứng khi người dùng rê chuột vào đồ thị (tự ẩn khi chuột rời khỏi).

### 4.3. Nâng cấp `StatCard` (`lintask/ui/widgets/stat_card.py`)
- **Bố cục mới (`108px` height, `border-radius: 10px`):**
  - **Left Active Accent Pill:** Dùng widget thanh dọc `3px x 28px` bo tròn (`border-radius: 2px`) căn giữa bên trái khi active (chuẩn Windows 11), thay vì `border-left: 4px solid` làm méo góc bo của card.
  - **Icon + Title Row:** Thêm `IconWidget` nhỏ (`16px`) màu accent cạnh tiêu đề (`CPU`, `Memory`, `Disk`, `Network`).
  - **Phân cấp số liệu rõ ràng:**
    - Dòng chính: Con số nổi bật cỡ `17px Bold` (VD: `24.8%` hoặc `11.4 GB`).
    - Dòng phụ / bên phải: Thông số bổ trợ cỡ `11px` màu muted (VD: `3.60 GHz` hoặc `11.4 / 32.0 GB`).
  - **Sparkline:** Chiếm phần đáy card với `MiniSparklineWidget` mới (gradient fill + glowing dot).

---

## 5. Rà Soát & Nâng Cấp Chi Tiết Từng Tab

### 5.1. Performance Tab (`lintask/ui/tabs/performance_tab.py`)

#### Khắc phục chung cho cả 4 sub-page (CPU, Memory, Disk, Network):
- **Hero Header Bar:** Mỗi trang có tiêu đề lớn (`24px Bold`), tên phần cứng/giao diện ngay bên dưới (`12px` muted), và một **Hero KPI Value** cỡ `28px–32px Bold` mang màu accent ở góc phải (VD: `24.5%` cho CPU, `48.2%` cho Memory).
- **Spec Grid dạng Tile Cards:** Thay lưới 2x3 chữ đơn thuần bằng các ô mini-tile có phân cách tinh tế hoặc icon nhỏ, nhãn rõ ràng, số liệu căn chỉnh bằng font tabular.

#### Nâng cấp riêng từng trang (tận dụng dữ liệu sẵn có trong `metrics.py`):
1. **CPU Page:**
   - Thêm **`SegmentedWidget` (hoặc `Pivot`)** ở góc phải header để chuyển đổi giữa 2 chế độ:
     - **`Overall`**: Đồ thị tổng 60 giây hiện tại.
     - **`Logical Cores`**: Lưới các mini-graph hoặc thanh progress bar theo thời gian thực cho từng nhân từ `cpu.core_percents` (hỗ trợ tốt từ 4 đến 32+ luồng trong `QGridLayout` tự chia cột).
2. **Memory Page:**
   - Thêm **Memory Composition Stacked Bar** (thanh ngang chia đoạn màu trực quan ngay dưới đồ thị):
     - `In Use` (Violet `#8b5cf6`) | `Cached` (Blue `#3b82f6`) | `Buffers` (Teal `#14b8a6`) | `Free` (Muted).
     - Kèm chú thích (legend) hiển thị dung lượng từng phần.
   - Thêm **Swap Usage Bar** có % sử dụng rõ ràng (`swap_used / swap_total`).
3. **Disk Page:**
   - Chuyển đổi tự động đơn vị Y-axis của `MultiLineGraphWidget` (KB/s -> MB/s).
   - Thêm khu vực **Mounted Partitions** (dùng `disk.partitions`): hiển thị từng phân vùng (`/`, `/home`, v.v.) thành các thẻ gọn gồm tên mountpoint, filesystem (`ext4`, `btrfs`, `nvme`), dung lượng `Used / Total` và **ProgressBar đổi màu theo ngưỡng** (xanh `< 75%`, vàng `75–90%`, đỏ `> 90%`).
4. **Network Page:**
   - Hiển thị tên giao diện mạng chính (`net.primary_interface`) ở header và trạng thái kết nối.
   - Tách rõ 2 KPI card cho **Upload (Send)** và **Download (Receive)** với mũi tên icon trực quan (`↑` / `↓`), kèm danh sách các interface khác nếu có trong `net.interfaces`.

---

### 5.2. Processes Tab (`lintask/ui/tabs/processes_tab.py`, `process_model.py`)

1. **Triệt tiêu hiện tượng mất selection & giật bảng mỗi giây:**
   - Thay `beginResetModel()` / `endResetModel()` trong `ProcessTableModel.update_processes()` bằng cơ chế **lưu PID đang chọn + vị trí thanh cuộn dọc** trước khi cập nhật và khôi phục ngay sau đó (hoặc dùng `layoutChanged` / diff theo PID).
2. **Toolbar & Quick Filter Chips:**
   - Hàng trên gồm: `SearchLineEdit` + các nút lọc nhanh (`All`, `High CPU (>10%)`, `High RAM (>500MB)`, `My User`) + nút `End Task` (chỉ bật sáng khi có row đang được chọn).
   - Thêm **Summary Strip** nhỏ gọn phía trên hoặc dưới: `Total Processes` | `Running` | `Total Threads`.
3. **Custom Item Delegate (`ProcessItemDelegate`) cho TableView:**
   - **Cột Status:** Vẽ badge chấm tròn màu + chữ (`● Running` xanh, `○ Sleeping` xám, `⏸ Stopped` vàng, `✕ Zombie` đỏ) thay vì chữ thô.
   - **Cột CPU % & Memory:** Vẽ thanh mini progress bar mềm bo góc nằm phía sau con số (heatmap bar theo tỉ lệ % thay vì tô màu kín cả ô vuông).
4. **Process Inspector Panel (Tùy chọn ẩn/hiện khi chọn row):**
   - Một thẻ nhỏ gọn ở đáy bảng hiển thị nhanh thông tin tiến trình đang chọn: `PID`, `User`, `Command line` (rút gọn có nút Copy), và các nút thao tác nhanh (`End Task`, `Pause/Resume`, `Open Location`) giúp người dùng không bắt buộc phải chuột phải.
5. **Xác nhận an toàn:**
   - Thêm `MessageBox` xác nhận nhẹ khi `Force Kill (SIGKILL)` hoặc khi kill tiến trình thuộc `root` / tiến trình hệ thống quan trọng.

---

### 5.3. Startup Apps Tab (`lintask/ui/tabs/startup_tab.py`)

1. **Hiển thị Icon Ứng Dụng Thật:**
   - Đọc trường `Icon=` từ `.desktop` file (nếu có trong `StartupItem`) và dùng `QIcon.fromTheme(icon_name)` để hiển thị icon thật của app (Discord, Slack, Docker, v.v.).
   - Nếu không có icon theme, fallback sang **Avatar chữ cái đầu** với màu gradient được **hash theo tên app** (mỗi app một màu hài hòa thay vì tất cả đều là hình tròn xanh `#0284c7`).
2. **KPI Summary & Filter Bar:**
   - Thêm bộ lọc nhanh ngay cạnh ô search: `All (N)` | `Enabled (X)` | `Disabled (Y)` | `User / System`.
3. **Cải thiện `StartupItemCard`:**
   - Chuyển sang bố cục **2 cột responsive** (hoặc giới hạn `max-width` hợp lý) để card không bị kéo dài quá mức trên màn hình rộng.
   - Với item thuộc `System` (`/etc/xdg/autostart`, không thể xóa nếu không có quyền root): ẩn hoặc disable nút `Delete` kèm tooltip giải thích `"System-wide entry (read-only)"` thay vì để bấm vào rồi mới báo lỗi.
   - Thêm nút `Open Folder / View .desktop` cho người dùng nâng cao.

---

### 5.4. Services Tab (`lintask/ui/tabs/services_tab.py`, `service_model.py`)

1. **Async Loading (Không làm đơ UI):**
   - Đưa `self.mgr.scan_services()` và các lệnh `start/stop/restart/enable/disable` vào `QThread` / `QRunnable` kèm `IndeterminateProgressRing` nhỏ trên thanh công cụ khi đang tải.
2. **Header Summary Pills & Filter Chips:**
   - Hiển thị 3 pill thống kê nổi bật ở góc trên phải:
     - 🟢 `Active: N` (bấm vào để lọc ngay Active)
     - ⚪ `Inactive: N`
     - 🔴 `Failed: N` (nổi bật nếu `> 0`, bấm vào để lọc ngay các service lỗi)
3. **Smart Action Buttons:**
   - Tự động cập nhật trạng thái `setEnabled()` của các nút `Start`, `Stop`, `Restart` theo service đang chọn (VD: service đang chạy thì disable `Start`, bật `Stop` & `Restart`; chưa chọn dòng nào thì disable cả 3).
4. **Custom Status Pill Delegate:**
   - Cột `Status` vẽ dạng **rounded pill badge** (`Active`, `Inactive`, `Failed`) với màu chữ và nền hài hòa (hỗ trợ cả Dark & Light mode).
5. **Service Log / Detail Drawer (Nâng cấp giá trị cao):**
   - Khi chọn một service (hoặc bấm nút `View Logs`), mở panel nhỏ bên dưới hiển thị trạng thái chi tiết (`systemctl status` / 20 dòng log cuối từ `journalctl -u <service> -n 20 --no-pager`) bằng font monospace.

---

### 5.5. Settings Tab (`lintask/ui/tabs/settings_tab.py`)

1. **Sửa triệt để Light Theme + Thêm Accent Color Picker:**
   - Kết nối `theme_combo` với `ThemeManager` để đổi màu toàn bộ app + đồ thị + bảng.
   - Thêm thẻ **Accent Color** với 5–6 chấm màu tròn (Fluent Blue, Violet, Emerald, Amber, Rose) cho phép cá nhân hóa toàn bộ highlight & graph accent.
2. **Cải thiện About Card & System Info:**
   - Hiển thị icon `lintask.svg` (`48x48`) sắc nét thay vì icon GitHub nhỏ `24x24`.
   - Thêm thẻ **System Environment** nhỏ gọn hiển thị Distro, Kernel (`platform.release()`), Desktop Environment (`$XDG_CURRENT_DESKTOP`), PyQt6 version để tiện hỗ trợ debug / issue report.
3. **Bố cục chuẩn Settings Windows 11:**
   - Giới hạn `max-width: 820px` căn giữa (hoặc căn trái gọn gàng) trong `SmoothScrollArea` để các thẻ setting không bị giãn quá dài trên màn hình 2K/4K.

---

## 6. Lộ Trình Triển Khai Theo Giai Đoạn (Phased Roadmap)

Để nâng cấp an toàn, không làm vỡ logic hiện có và dễ kiểm thử từng bước, nên triển khai theo 4 đợt (PR/Milestone):

| Giai đoạn | Phạm vi file | Nội dung công việc chính | Kết quả đạt được |
| :--- | :--- | :--- | :--- |
| **Phase 1: Foundation & Theme Engine** | `lintask/ui/theme.py` (mới), `lintask/app.py`, `lintask/ui/main_window.py`, `lintask/ui/tabs/settings_tab.py` | - Tạo `ThemeManager` + Design Tokens (Dark/Light + Accent).<br>- Sửa `QFont` fallback + font số tabular.<br>- Thêm `QSettings` lưu cấu hình.<br>- Nâng cấp sidebar header & phím tắt. | Giao diện đồng bộ màu sắc, chuyển Dark/Light mượt 100%, nhớ cài đặt sau khi tắt app. |
| **Phase 2: Graphs & StatCards ("Wow" Factor)** | `lintask/ui/widgets/live_graph.py`, `lintask/ui/widgets/stat_card.py`, `lintask/ui/tabs/performance_tab.py` | - Viết lại `MiniSparklineWidget` bằng `QPainter` nền trong suốt + gradient.<br>- Nâng cấp `LiveGraphWidget` & `MultiLineGraphWidget` với `QLinearGradient`, trục thời gian, đơn vị động, hover tooltip.<br>- Bổ sung Per-Core CPU grid, Memory stacked bar, Disk partitions bars, Network interface card. | Màn hình Performance đạt độ hoàn thiện và chiều sâu thị giác cao nhất. |
| **Phase 3: Data Tables & Delegates** | `lintask/ui/tabs/processes_tab.py`, `lintask/models/process_model.py`, `lintask/ui/tabs/services_tab.py`, `lintask/models/service_model.py` | - Giữ selection & scroll khi update Processes.<br>- Thêm `ItemDelegate` vẽ Status Pill & inline Heatmap Bar.<br>- Đưa `scan_services()` chạy async.<br>- Thêm Inspector / Log drawer & smart button states. | Bảng Processes & Services mượt mà, không giật, dễ đọc tải hệ thống trong 1 giây. |
| **Phase 4: Polish & Startup UX** | `lintask/ui/tabs/startup_tab.py`, `lintask/models/startup_item.py`, `lintask/core/startup_mgr.py` | - Load icon thật từ theme cho Startup Apps + color-hashed fallback.<br>- Thêm filter chips & KPI summary.<br>- Khóa nút xóa với System entry + layout responsive. | Toàn bộ 5 tab đạt sự nhất quán tuyệt đối về thẩm mỹ và trải nghiệm người dùng. |
