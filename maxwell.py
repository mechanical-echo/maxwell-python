#!/usr/bin/env python3
import sys
import os
import json
import subprocess
import time
from pathlib import Path
from typing import Optional
from dataclasses import dataclass
from PyQt6.QtWidgets import (
    QApplication, QWidget, QLabel, QPushButton, QVBoxLayout, QHBoxLayout,
    QDialog, QTableWidget, QTableWidgetItem, QCheckBox, QHeaderView,
    QFileDialog, QLineEdit, QAbstractItemView
)
from PyQt6.QtCore import Qt, QTimer, QPoint, QSize, QPropertyAnimation, QEasingCurve, pyqtSignal, QThread, QObject
from PyQt6.QtGui import QMovie, QFont, QPainter, QPainterPath, QColor, QBrush, QCursor
import math

if sys.platform == "win32":
    CLAUDE_DIR = Path(os.environ.get("TEMP", "C:/Temp")) / "maxwell_claude"
    CONFIG_DIR = Path(os.environ.get("APPDATA", Path.home())) / ".maxwell"
    CLAUDE_PROJECTS_DIR = Path(os.environ.get("APPDATA", Path.home())) / ".claude" / "projects"
else:
    CLAUDE_DIR = Path("/tmp/maxwell_claude")
    CONFIG_DIR = Path.home() / ".maxwell"
    CLAUDE_PROJECTS_DIR = Path.home() / ".claude" / "projects"

CONFIG_FILE = CONFIG_DIR / "config.json"
SETTINGS_FILE = CONFIG_DIR / "settings.json"

TOOL_ICONS = {
    "Bash": "🖥️",
    "Edit": "✏️",
    "Write": "📝",
    "Read": "📖",
    "Task": "📋",
    "default": "🔧"
}

MEOW_TEXTS = [
    "meow!",
    "meow?",
    "meow~",
    "meow.",
    "meow...",
    "meow!!",
]

import random


@dataclass
class RemoteServer:
    name: str
    host: str
    user: str
    ssh_key: str
    enabled: bool


@dataclass
class ClaudeSession:
    tool: str
    cmd: str
    cwd: str
    timestamp: float
    session: str
    remote_name: Optional[str] = None


@dataclass
class FinishedSession:
    session_id: str
    message: str
    timestamp: float


class SpeechBubble(QWidget):
    clicked = pyqtSignal()

    def __init__(self, text: str, parent=None, is_finished: bool = False):
        super().__init__(parent)
        self.text = text
        self.is_finished = is_finished
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint |
            Qt.WindowType.WindowStaysOnTopHint |
            Qt.WindowType.Tool |
            Qt.WindowType.BypassWindowManagerHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_MacAlwaysShowToolWindow, True)

        font = QFont("Segoe UI" if sys.platform == "win32" else "SF Pro Text", 12)
        self.label = QLabel(text, self)
        self.label.setFont(font)
        self.label.setStyleSheet("color: black;")
        self.label.setWordWrap(True)
        self.label.setMaximumWidth(300)
        self.label.adjustSize()

        padding = 16
        tail_height = 10
        self.bubble_width = min(self.label.width() + padding * 2, 320)
        self.bubble_height = self.label.height() + padding * 2 + tail_height

        self.setFixedSize(self.bubble_width, self.bubble_height)
        self.label.move(padding, padding)

        if is_finished:
            self.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        path = QPainterPath()
        tail_height = 10
        radius = 12
        rect_height = self.height() - tail_height

        path.addRoundedRect(0, 0, self.width(), rect_height, radius, radius)

        tail_x = self.width() // 2
        path.moveTo(tail_x - 8, rect_height)
        path.lineTo(tail_x, self.height())
        path.lineTo(tail_x + 8, rect_height)

        if self.is_finished:
            painter.setBrush(QBrush(QColor(220, 252, 231, 240)))
        else:
            painter.setBrush(QBrush(QColor(255, 255, 255, 240)))
        painter.setPen(QColor(200, 200, 200))
        painter.drawPath(path)

    def mousePressEvent(self, event):
        if self.is_finished:
            self.clicked.emit()


class SettingsDialog(QDialog):
    def __init__(self, servers: list[RemoteServer], parent=None):
        super().__init__(parent)
        self.servers = servers.copy()
        self.setWindowTitle("Maxwell Settings")
        self.setMinimumSize(600, 300)
        self.setup_ui()

    def setup_ui(self):
        layout = QVBoxLayout(self)

        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["Name", "Host", "User", "SSH Key", "Enabled"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        layout.addWidget(self.table)

        for server in self.servers:
            self.add_server_row(server)

        btn_layout = QHBoxLayout()
        add_btn = QPushButton("Add")
        add_btn.clicked.connect(self.add_server)
        remove_btn = QPushButton("Remove")
        remove_btn.clicked.connect(self.remove_server)
        save_btn = QPushButton("Save")
        save_btn.clicked.connect(self.accept)

        btn_layout.addWidget(add_btn)
        btn_layout.addWidget(remove_btn)
        btn_layout.addStretch()
        btn_layout.addWidget(save_btn)
        layout.addLayout(btn_layout)

    def add_server_row(self, server: Optional[RemoteServer] = None):
        row = self.table.rowCount()
        self.table.insertRow(row)

        self.table.setItem(row, 0, QTableWidgetItem(server.name if server else ""))
        self.table.setItem(row, 1, QTableWidgetItem(server.host if server else ""))
        self.table.setItem(row, 2, QTableWidgetItem(server.user if server else ""))

        key_widget = QWidget()
        key_layout = QHBoxLayout(key_widget)
        key_layout.setContentsMargins(0, 0, 0, 0)
        key_edit = QLineEdit(server.ssh_key if server else "")
        key_btn = QPushButton("...")
        key_btn.setMaximumWidth(30)
        key_btn.clicked.connect(lambda: self.browse_key(key_edit))
        key_layout.addWidget(key_edit)
        key_layout.addWidget(key_btn)
        self.table.setCellWidget(row, 3, key_widget)

        checkbox = QCheckBox()
        checkbox.setChecked(server.enabled if server else True)
        checkbox_widget = QWidget()
        checkbox_layout = QHBoxLayout(checkbox_widget)
        checkbox_layout.addWidget(checkbox)
        checkbox_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        checkbox_layout.setContentsMargins(0, 0, 0, 0)
        self.table.setCellWidget(row, 4, checkbox_widget)

    def add_server(self):
        self.add_server_row()

    def remove_server(self):
        rows = set(item.row() for item in self.table.selectedItems())
        for row in sorted(rows, reverse=True):
            self.table.removeRow(row)

    def browse_key(self, line_edit: QLineEdit):
        path, _ = QFileDialog.getOpenFileName(self, "Select SSH Key")
        if path:
            line_edit.setText(path)

    def get_servers(self) -> list[RemoteServer]:
        servers = []
        for row in range(self.table.rowCount()):
            name = self.table.item(row, 0).text() if self.table.item(row, 0) else ""
            host = self.table.item(row, 1).text() if self.table.item(row, 1) else ""
            user = self.table.item(row, 2).text() if self.table.item(row, 2) else ""

            key_widget = self.table.cellWidget(row, 3)
            key_edit = key_widget.findChild(QLineEdit)
            ssh_key = key_edit.text() if key_edit else ""

            checkbox_widget = self.table.cellWidget(row, 4)
            checkbox = checkbox_widget.findChild(QCheckBox)
            enabled = checkbox.isChecked() if checkbox else True

            if name and host:
                servers.append(RemoteServer(name, host, user, ssh_key, enabled))
        return servers


class ClaudeMonitor:
    def __init__(self):
        self.servers: list[RemoteServer] = []
        self.dismissed_sessions: set[str] = set()
        self.load_config()

    def load_config(self):
        if CONFIG_FILE.exists():
            try:
                with open(CONFIG_FILE) as f:
                    data = json.load(f)
                    self.servers = [
                        RemoteServer(**s) for s in data.get("servers", [])
                    ]
            except Exception:
                pass

    def save_config(self):
        CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        with open(CONFIG_FILE, "w") as f:
            json.dump({
                "servers": [
                    {"name": s.name, "host": s.host, "user": s.user, "ssh_key": s.ssh_key, "enabled": s.enabled}
                    for s in self.servers
                ]
            }, f, indent=2)

    def check_local_sessions(self) -> list[ClaudeSession]:
        sessions = []
        if not CLAUDE_DIR.exists():
            return sessions

        now = time.time()
        for file in CLAUDE_DIR.glob("*.json"):
            try:
                with open(file) as f:
                    data = json.load(f)
                    timestamp = data.get("time", 0)
                    age = now - timestamp
                    if 2 <= age <= 120:
                        sessions.append(ClaudeSession(
                            tool=data.get("tool", "unknown"),
                            cmd=data.get("cmd", ""),
                            cwd=data.get("cwd", ""),
                            timestamp=timestamp,
                            session=data.get("session", "")
                        ))
            except Exception:
                continue
        return sessions

    def check_remote_sessions(self) -> list[ClaudeSession]:
        sessions = []
        for server in self.servers:
            if not server.enabled:
                continue
            try:
                cmd = ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=5"]
                if server.ssh_key:
                    cmd.extend(["-i", server.ssh_key])
                cmd.extend([f"{server.user}@{server.host}", "cat /tmp/maxwell_claude/*.json 2>/dev/null"])

                result = subprocess.run(cmd, capture_output=True, text=True, timeout=10)
                if result.returncode == 0 and result.stdout.strip():
                    for line in result.stdout.strip().split("\n"):
                        if not line.strip():
                            continue
                        try:
                            if line.startswith("{"):
                                data = json.loads(line)
                            else:
                                continue
                            now = time.time()
                            timestamp = data.get("time", 0)
                            age = now - timestamp
                            if 2 <= age <= 120:
                                sessions.append(ClaudeSession(
                                    tool=data.get("tool", "unknown"),
                                    cmd=data.get("cmd", ""),
                                    cwd=data.get("cwd", ""),
                                    timestamp=timestamp,
                                    session=data.get("session", ""),
                                    remote_name=server.name
                                ))
                        except json.JSONDecodeError:
                            continue
            except Exception:
                continue
        return sessions

    def check_finished_sessions(self) -> list[FinishedSession]:
        finished = []
        if not CLAUDE_PROJECTS_DIR.exists():
            return finished

        now = time.time()
        active_sessions = set()
        if CLAUDE_DIR.exists():
            for file in CLAUDE_DIR.glob("*.json"):
                try:
                    with open(file) as f:
                        data = json.load(f)
                        active_sessions.add(data.get("session", ""))
                except Exception:
                    continue

        for project_dir in CLAUDE_PROJECTS_DIR.iterdir():
            if not project_dir.is_dir():
                continue
            for jsonl_file in project_dir.glob("*.jsonl"):
                try:
                    mtime = jsonl_file.stat().st_mtime
                    age = now - mtime
                    session_id = jsonl_file.stem

                    if session_id in self.dismissed_sessions:
                        continue
                    if session_id in active_sessions:
                        continue
                    if not (5 <= age <= 300):
                        continue

                    last_prompt = ""
                    with open(jsonl_file) as f:
                        for line in f:
                            try:
                                entry = json.loads(line)
                                if entry.get("type") == "human":
                                    msg = entry.get("message", {})
                                    if isinstance(msg, dict):
                                        content = msg.get("content", "")
                                        if isinstance(content, str) and content:
                                            last_prompt = content[:100]
                            except Exception:
                                continue

                    if last_prompt:
                        finished.append(FinishedSession(
                            session_id=session_id,
                            message=last_prompt,
                            timestamp=mtime
                        ))
                except Exception:
                    continue

        return finished

    def dismiss_session(self, session_id: str):
        self.dismissed_sessions.add(session_id)


class MonitorWorker(QObject):
    results_ready = pyqtSignal(list, list, list)

    def __init__(self, monitor: ClaudeMonitor):
        super().__init__()
        self.monitor = monitor

    def check(self):
        local_sessions = self.monitor.check_local_sessions()
        remote_sessions = self.monitor.check_remote_sessions()
        finished_sessions = self.monitor.check_finished_sessions()
        self.results_ready.emit(local_sessions, remote_sessions, finished_sessions)


class MaxwellWindow(QWidget):
    def __init__(self):
        super().__init__()
        self.monitor = ClaudeMonitor()
        self.bubbles: list[SpeechBubble] = []
        self.finished_bubbles: dict[str, SpeechBubble] = {}
        self.meow_bubble: Optional[SpeechBubble] = None
        self.is_jumping = False
        self.jump_timer: Optional[QTimer] = None
        self.jump_step = 0
        self.base_y = 0
        self.scale_cooldown = False

        self.worker_thread = QThread()
        self.worker = MonitorWorker(self.monitor)
        self.worker.moveToThread(self.worker_thread)
        self.worker.results_ready.connect(self.handle_claude_results)
        self.worker_thread.start()

        self.setup_ui()
        self.load_settings()
        self.setup_timers()

    def setup_ui(self):
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint |
            Qt.WindowType.WindowStaysOnTopHint |
            Qt.WindowType.Tool |
            Qt.WindowType.BypassWindowManagerHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_MacAlwaysShowToolWindow, True)

        self.gif_label = QLabel(self)
        script_dir = Path(__file__).parent
        gif_path = script_dir / "Maxwell.gif"
        self.movie = QMovie(str(gif_path))
        self.gif_label.setMovie(self.movie)
        self.movie.jumpToFrame(0)
        self.original_gif_size = self.movie.currentPixmap().size()
        self.movie.start()

        self.buttons_widget = QWidget(self)
        self.buttons_widget.hide()
        btn_layout = QHBoxLayout(self.buttons_widget)
        btn_layout.setContentsMargins(0, 0, 0, 0)
        btn_layout.setSpacing(2)

        btn_style = """
            QPushButton {
                background-color: rgba(255, 255, 255, 200);
                border: 1px solid #ccc;
                border-radius: 10px;
                font-size: 12px;
                min-width: 20px;
                min-height: 20px;
                color: black;
            }
            QPushButton:hover {
                background-color: rgba(230, 230, 230, 220);
            }
        """

        settings_btn = QPushButton("⚙️")
        settings_btn.setStyleSheet(btn_style)
        settings_btn.clicked.connect(self.open_settings)

        shrink_btn = QPushButton("−")
        shrink_btn.setStyleSheet(btn_style)
        shrink_btn.setAutoRepeat(False)
        shrink_btn.clicked.connect(self.shrink_window)

        grow_btn = QPushButton("+")
        grow_btn.setStyleSheet(btn_style)
        grow_btn.setAutoRepeat(False)
        grow_btn.clicked.connect(self.grow_window)

        close_btn = QPushButton("✕")
        close_btn.setStyleSheet(btn_style)
        close_btn.clicked.connect(QApplication.instance().quit)

        btn_layout.addWidget(settings_btn)
        btn_layout.addWidget(shrink_btn)
        btn_layout.addWidget(grow_btn)
        btn_layout.addWidget(close_btn)

        self.current_scale = 1.0
        self.update_size()

        self.drag_start_pos = None

    def update_size(self):
        if self.original_gif_size:
            scaled_size = QSize(
                int(self.original_gif_size.width() * self.current_scale),
                int(self.original_gif_size.height() * self.current_scale)
            )
            self.gif_label.setFixedSize(scaled_size)
            self.setFixedSize(scaled_size)
            self.movie.setScaledSize(scaled_size)
            self.buttons_widget.move(5, 5)

    def shrink_window(self):
        if self.scale_cooldown:
            return
        self.scale_cooldown = True
        self.current_scale *= 0.8
        self.current_scale = max(0.3, min(3.0, self.current_scale))
        self.update_size()
        self.update_bubble_positions()
        self.save_settings()
        QTimer.singleShot(300, self.reset_cooldown)

    def grow_window(self):
        if self.scale_cooldown:
            return
        self.scale_cooldown = True
        self.current_scale *= 1.2
        self.current_scale = max(0.3, min(3.0, self.current_scale))
        self.update_size()
        self.update_bubble_positions()
        self.save_settings()
        QTimer.singleShot(300, self.reset_cooldown)

    def reset_cooldown(self):
        self.scale_cooldown = False

    def setup_timers(self):
        self.poll_timer = QTimer(self)
        self.poll_timer.timeout.connect(self.trigger_check)
        self.poll_timer.start(2000)

        QTimer.singleShot(500, self.trigger_check)

    def trigger_check(self):
        QTimer.singleShot(0, self.worker.check)

    def handle_claude_results(self, local_sessions, remote_sessions, finished_sessions):
        all_sessions = local_sessions + remote_sessions

        for bubble in self.bubbles:
            bubble.close()
        self.bubbles.clear()

        if all_sessions:
            for session in all_sessions:
                icon = TOOL_ICONS.get(session.tool, TOOL_ICONS["default"])
                folder = Path(session.cwd).name if session.cwd else "unknown"
                prefix = f"[{session.remote_name}] " if session.remote_name else ""
                text = f"{prefix}{icon} {session.tool}\n📁 {folder}"

                bubble = SpeechBubble(text)
                bubble.show()
                self.bubbles.append(bubble)

            if not self.is_jumping:
                self.start_jumping()
        else:
            self.stop_jumping()

        current_finished_ids = {s.session_id for s in finished_sessions}
        for session_id in list(self.finished_bubbles.keys()):
            if session_id not in current_finished_ids:
                self.finished_bubbles[session_id].close()
                del self.finished_bubbles[session_id]

        for session in finished_sessions:
            if session.session_id not in self.finished_bubbles:
                text = f"✅ Finished\n{session.message[:50]}..."
                bubble = SpeechBubble(text, is_finished=True)
                bubble.clicked.connect(lambda sid=session.session_id: self.dismiss_finished(sid))
                bubble.show()
                self.finished_bubbles[session.session_id] = bubble

        self.update_bubble_positions()

    def dismiss_finished(self, session_id: str):
        self.monitor.dismiss_session(session_id)
        if session_id in self.finished_bubbles:
            self.finished_bubbles[session_id].close()
            del self.finished_bubbles[session_id]
        self.update_bubble_positions()

    def update_bubble_positions(self):
        pos = self.pos()
        window_width = self.width()
        offset_y = 10

        all_bubbles = self.bubbles + list(self.finished_bubbles.values())
        if self.meow_bubble:
            all_bubbles = [self.meow_bubble] + all_bubbles
        for bubble in all_bubbles:
            bubble_x = pos.x() + (window_width - bubble.width()) // 2
            bubble_y = pos.y() - bubble.height() - offset_y
            bubble.move(bubble_x, bubble_y)
            offset_y += bubble.height() + 5

    def start_jumping(self):
        if self.is_jumping:
            return
        self.is_jumping = True
        self.base_y = self.y()
        self.jump_step = 0

        self.jump_timer = QTimer(self)
        self.jump_timer.timeout.connect(self.jump_animation_step)
        self.jump_timer.start(20)

    def stop_jumping(self):
        if not self.is_jumping:
            return
        self.is_jumping = False
        if self.jump_timer:
            self.jump_timer.stop()
            self.jump_timer = None
        self.move(self.x(), self.base_y)
        self.update_bubble_positions()

    def jump_animation_step(self):
        total_steps = 20
        jump_height = 20

        self.jump_step = (self.jump_step + 1) % total_steps
        progress = self.jump_step / total_steps
        offset = math.sin(progress * math.pi) * jump_height

        self.move(self.x(), int(self.base_y - offset))
        self.update_bubble_positions()

    def do_single_jump(self):
        if self.is_jumping:
            return

        self.base_y = self.y()
        self.jump_step = 0

        def animate():
            total_steps = 12
            jump_height = 15

            self.jump_step += 1
            if self.jump_step >= total_steps:
                self.move(self.x(), self.base_y)
                self.update_bubble_positions()
                timer.stop()
                return

            progress = self.jump_step / total_steps
            offset = math.sin(progress * math.pi) * jump_height
            self.move(self.x(), int(self.base_y - offset))
            self.update_bubble_positions()

        timer = QTimer(self)
        timer.timeout.connect(animate)
        timer.start(20)

    def enterEvent(self, event):
        self.buttons_widget.show()

    def leaveEvent(self, event):
        self.buttons_widget.hide()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.drag_start_pos = event.globalPosition().toPoint() - self.pos()

    def mouseMoveEvent(self, event):
        if self.drag_start_pos and event.buttons() == Qt.MouseButton.LeftButton:
            new_pos = event.globalPosition().toPoint() - self.drag_start_pos
            self.move(new_pos)
            if not self.is_jumping:
                self.base_y = new_pos.y()
            self.update_bubble_positions()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            if self.drag_start_pos:
                moved_distance = (event.globalPosition().toPoint() - self.pos() - self.drag_start_pos).manhattanLength()
                if moved_distance < 5:
                    self.do_single_jump()
                    self.show_meow()
            self.drag_start_pos = None
            self.save_settings()

    def show_meow(self):
        if self.meow_bubble:
            self.meow_bubble.close()
            self.meow_bubble = None

        text = random.choice(MEOW_TEXTS)
        self.meow_bubble = SpeechBubble(text)
        self.meow_bubble.show()
        self.update_bubble_positions()

        QTimer.singleShot(1500, self.hide_meow)

    def hide_meow(self):
        if self.meow_bubble:
            self.meow_bubble.close()
            self.meow_bubble = None
            self.update_bubble_positions()

    def open_settings(self):
        dialog = SettingsDialog(self.monitor.servers, self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.monitor.servers = dialog.get_servers()
            self.monitor.save_config()

    def load_settings(self):
        if SETTINGS_FILE.exists():
            try:
                with open(SETTINGS_FILE) as f:
                    data = json.load(f)
                    self.move(data.get("x", 100), data.get("y", 100))
                    self.current_scale = data.get("scale", 1.0)
                    self.base_y = data.get("y", 100)
                    self.update_size()
            except Exception:
                pass

    def save_settings(self):
        CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        with open(SETTINGS_FILE, "w") as f:
            json.dump({
                "x": self.x(),
                "y": self.base_y if self.is_jumping else self.y(),
                "scale": self.current_scale
            }, f)

    def closeEvent(self, event):
        self.save_settings()
        self.worker_thread.quit()
        self.worker_thread.wait()
        if self.meow_bubble:
            self.meow_bubble.close()
        for bubble in self.bubbles:
            bubble.close()
        for bubble in self.finished_bubbles.values():
            bubble.close()
        super().closeEvent(event)


def main():
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(True)

    window = MaxwellWindow()
    window.show()

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
