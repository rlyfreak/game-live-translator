import queue

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QApplication,
    QLabel,
    QVBoxLayout,
    QWidget,
)


class SubtitleOverlay(QWidget):
    def __init__(self, subtitle_queue):
        super().__init__()

        self.subtitle_queue = subtitle_queue

        self._setup_window()
        self._setup_ui()

        # Проверяем очередь субтитров ~30 раз/сек.
        self.update_timer = QTimer(self)
        self.update_timer.timeout.connect(
            self._check_subtitle_queue
        )
        self.update_timer.start(33)

        # Через несколько секунд без новых фраз
        # субтитр исчезает.
        self.hide_timer = QTimer(self)
        self.hide_timer.setSingleShot(True)
        self.hide_timer.timeout.connect(
            self._hide_subtitles
        )

        self.hide()

    def _setup_window(self):
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowTransparentForInput
        )

        self.setAttribute(
            Qt.WidgetAttribute.WA_TranslucentBackground,
            True,
        )

        self.setAttribute(
            Qt.WidgetAttribute.WA_ShowWithoutActivating,
            True,
        )

        self.setAttribute(
            Qt.WidgetAttribute.WA_TransparentForMouseEvents,
            True,
        )

        screen = QApplication.primaryScreen()
        geometry = screen.availableGeometry()

        width = min(1000, geometry.width() - 80)
        height = 170

        x = geometry.x() + (
            geometry.width() - width
        ) // 2

        y = (
            geometry.y()
            + geometry.height()
            - height
            - 90
        )

        self.setGeometry(
            x,
            y,
            width,
            height,
        )

    def _setup_ui(self):
        layout = QVBoxLayout(self)

        layout.setContentsMargins(
            20,
            10,
            20,
            10,
        )

        layout.setSpacing(5)

        self.english_label = QLabel()
        self.russian_label = QLabel()

        self.english_label.setAlignment(
            Qt.AlignmentFlag.AlignCenter
        )

        self.russian_label.setAlignment(
            Qt.AlignmentFlag.AlignCenter
        )

        self.english_label.setWordWrap(True)
        self.russian_label.setWordWrap(True)

        english_font = QFont(
            "Segoe UI",
            14,
        )

        russian_font = QFont(
            "Segoe UI",
            21,
        )

        russian_font.setBold(True)

        self.english_label.setFont(
            english_font
        )

        self.russian_label.setFont(
            russian_font
        )

        self.english_label.setStyleSheet(
            """
            QLabel {
                color: rgba(235, 235, 235, 220);
                background: transparent;
                padding: 3px;
            }
            """
        )

        self.russian_label.setStyleSheet(
            """
            QLabel {
                color: white;
                background-color: rgba(0, 0, 0, 175);
                border-radius: 10px;
                padding: 8px 16px;
            }
            """
        )

        layout.addStretch()

        layout.addWidget(
            self.english_label
        )

        layout.addWidget(
            self.russian_label
        )

    def _check_subtitle_queue(self):
        latest = None

        while True:
            try:
                latest = (
                    self.subtitle_queue.get_nowait()
                )
            except queue.Empty:
                break

        if latest is None:
            return

        english = latest.get(
            "english",
            "",
        ).strip()

        russian = latest.get(
            "russian",
            "",
        ).strip()

        self.english_label.setText(
            english
        )

        self.russian_label.setText(
            russian
        )

        if english or russian:
            self.show()
            self.raise_()

            # Показываем фразу 4.5 секунды.
            self.hide_timer.start(4500)

    def _hide_subtitles(self):
        self.english_label.clear()
        self.russian_label.clear()

        self.hide()