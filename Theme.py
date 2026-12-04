"""Design tokens, shared widgets and the Qt style sheet for the whole app.

The palette is a port of the reference design system: a near-black page
(#0a0a0a) with a single indigo glow at the top, flat #141414 cards that use
alpha hairlines instead of shadows, six steps of white text opacity, and
indigo tinted fills (never solid saturated paint) for primary affordances.
"""

from __future__ import annotations

from string import Template

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import (
    QColor,
    QFont,
    QPainter,
    QPaintEvent,
    QPalette,
    QPen,
    QRadialGradient,
)
from PySide6.QtWidgets import (
    QAbstractButton,
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

# --- surfaces and hairlines

PAGE = "#0a0a0a"
SURFACE = "#141414"
SURFACE_RAISED = "#1a1a1a"
SURFACE_INSET = "#0f0f0f"
HEADER = "#000000"
CARD_BORDER = "rgba(255, 255, 255, 26)"
CARD_BORDER_TOP = "rgba(255, 255, 255, 38)"
CARD_BORDER_HOVER = "rgba(255, 255, 255, 51)"
HAIRLINE = "rgba(255, 255, 255, 20)"

# --- foreground: exactly six opacity steps, no in-between values

FG = "#ffffff"
FG_80 = "rgba(255, 255, 255, 204)"
FG_70 = "rgba(255, 255, 255, 179)"
FG_60 = "rgba(255, 255, 255, 153)"
FG_45 = "rgba(255, 255, 255, 115)"
FG_35 = "rgba(255, 255, 255, 89)"

# --- accent (indigo) used as tinted glass, not as solid paint

ACCENT = "#6366f1"
ACCENT_LINE = "#818cf8"
ACCENT_SOFT = "#a5b4fc"
ACCENT_FILL = "rgba(99, 102, 241, 46)"
ACCENT_FILL_HOVER = "rgba(99, 102, 241, 71)"
ACCENT_FILL_ACTIVE = "rgba(99, 102, 241, 97)"
ACCENT_BORDER = "rgba(99, 102, 241, 122)"
ACCENT_BORDER_HOVER = "rgba(129, 140, 248, 179)"
SELECTION = "rgba(99, 102, 241, 92)"

# --- semantic notes: foreground + background + border always travel together

DANGER = "#f87171"
DANGER_FILL = "rgba(239, 68, 68, 41)"
DANGER_FILL_HOVER = "rgba(239, 68, 68, 71)"
DANGER_FILL_ACTIVE = "rgba(239, 68, 68, 97)"
DANGER_BORDER = "rgba(239, 68, 68, 112)"
DANGER_NOTE_FG = "rgba(254, 202, 202, 235)"
DANGER_NOTE_BG = "rgba(239, 68, 68, 31)"
DANGER_NOTE_BORDER = "rgba(239, 68, 68, 82)"

WARNING = "#fbbf24"
WARNING_NOTE_FG = "rgba(253, 230, 138, 240)"
WARNING_NOTE_BG = "rgba(245, 158, 11, 31)"
WARNING_NOTE_BORDER = "rgba(245, 158, 11, 82)"

SUCCESS = "#4ade80"
SUCCESS_NOTE_FG = "rgba(187, 247, 208, 240)"
SUCCESS_NOTE_BG = "rgba(34, 197, 94, 31)"
SUCCESS_NOTE_BORDER = "rgba(34, 197, 94, 82)"

# --- chrome

SCROLL_THUMB = "#262626"
SCROLL_THUMB_HOVER = "#4d4d4d"

FONT_UI_FAMILIES = (
    "Microsoft YaHei UI",
    "Segoe UI",
    "Noto Sans SC",
    "PingFang SC",
    "sans-serif",
)
FONT_MONO_FAMILIES = (
    "Cascadia Mono",
    "JetBrains Mono",
    "Consolas",
    "Courier New",
    "monospace",
)


def _font_stack(families: tuple[str, ...]) -> str:
    return ", ".join(f'"{name}"' if " " in name else name for name in families)


FONT_UI = _font_stack(FONT_UI_FAMILIES)
FONT_MONO = _font_stack(FONT_MONO_FAMILIES)

_QSS = """
QWidget {
    color: $FG_70;
    font-size: 13px;
}
QMainWindow, QDialog { background: $PAGE; }
QLabel { background: transparent; }
QToolTip {
    background: $SURFACE_RAISED;
    color: $FG;
    border: 1px solid $CARD_BORDER;
    padding: 6px 8px;
}

/* ---- app header ---- */
QFrame#appHeader {
    background: $HEADER;
    border: none;
    border-bottom: 1px solid $HAIRLINE;
}
QLabel#brandTitle { color: $FG; font-size: 15px; font-weight: 600; }
QLabel#versionBadge {
    color: $FG_45;
    background: rgba(255, 255, 255, 13);
    border: 1px solid $CARD_BORDER;
    border-radius: 9px;
    padding: 1px 8px;
    font-size: 11px;
    font-weight: 500;
}
QLabel#pageTitle { color: $FG; font-size: 14px; font-weight: 600; }

/* ---- status pill ---- */
QFrame#statusPill {
    background: rgba(255, 255, 255, 13);
    border: 1px solid $CARD_BORDER;
    border-radius: 12px;
}
QFrame#statusPill[state="running"] {
    background: $SUCCESS_NOTE_BG;
    border-color: $SUCCESS_NOTE_BORDER;
}
QFrame#statusDot { background: $FG_35; border-radius: 4px; }
QFrame#statusDot[state="running"] { background: $SUCCESS; }
QLabel#statusText { color: $FG_70; font-size: 12px; font-weight: 600; }
QLabel#statusText[state="running"] { color: $SUCCESS_NOTE_FG; }

/* ---- cards ---- */
QFrame#card {
    background: $SURFACE;
    border: 1px solid $CARD_BORDER;
    border-top-color: $CARD_BORDER_TOP;
    border-radius: 16px;
}
QLabel#cardTitle { color: $FG; font-size: 14px; font-weight: 600; }
QLabel#cardCaption { color: $FG_45; font-size: 12px; }
QLabel#fieldLabel { color: $FG_45; font-size: 11px; font-weight: 600; }

/* ---- buttons ---- */
QPushButton {
    min-height: 34px;
    padding: 0 16px;
    border: 1px solid $CARD_BORDER_TOP;
    border-radius: 12px;
    background: rgba(255, 255, 255, 13);
    color: $FG_70;
    font-size: 13px;
    font-weight: 500;
}
QPushButton:hover {
    background: rgba(255, 255, 255, 26);
    border-color: $CARD_BORDER_HOVER;
    color: $FG;
}
QPushButton:pressed { background: rgba(255, 255, 255, 38); }
QPushButton:disabled {
    background: rgba(255, 255, 255, 6);
    border-color: rgba(255, 255, 255, 20);
    color: $FG_35;
}
QPushButton[variant="primary"] {
    background: $ACCENT_FILL;
    border-color: $ACCENT_BORDER;
    color: $FG;
    font-weight: 600;
}
QPushButton[variant="primary"]:hover {
    background: $ACCENT_FILL_HOVER;
    border-color: $ACCENT_BORDER_HOVER;
    color: $FG;
}
QPushButton[variant="primary"]:pressed { background: $ACCENT_FILL_ACTIVE; }
QPushButton[variant="primary"]:disabled {
    background: rgba(255, 255, 255, 6);
    border-color: rgba(255, 255, 255, 20);
    color: $FG_35;
}
QPushButton[variant="danger"] {
    background: $DANGER_FILL;
    border-color: $DANGER_BORDER;
    color: $FG;
    font-weight: 600;
}
QPushButton[variant="danger"]:hover {
    background: $DANGER_FILL_HOVER;
    border-color: $DANGER;
    color: $FG;
}
QPushButton[variant="danger"]:pressed { background: $DANGER_FILL_ACTIVE; }
QPushButton[variant="danger"]:disabled {
    background: rgba(255, 255, 255, 6);
    border-color: rgba(255, 255, 255, 20);
    color: $FG_35;
}
QPushButton[variant="ghost"] {
    background: transparent;
    border-color: transparent;
    color: $FG_60;
}
QPushButton[variant="ghost"]:hover {
    background: rgba(255, 255, 255, 15);
    border-color: transparent;
    color: $FG;
}
QPushButton[variant="ghost"]:pressed { background: rgba(255, 255, 255, 26); }
QPushButton[size="sm"] {
    min-height: 28px;
    padding: 0 12px;
    border-radius: 9px;
    font-size: 12px;
}

/* ---- inputs ---- */
QLineEdit, QSpinBox, QComboBox, QPlainTextEdit {
    background: rgba(255, 255, 255, 10);
    border: 1px solid rgba(255, 255, 255, 33);
    border-radius: 10px;
    padding: 6px 10px;
    color: $FG;
    selection-background-color: $SELECTION;
    selection-color: $FG;
}
QLineEdit, QSpinBox, QComboBox { min-height: 20px; }
QLineEdit:hover, QSpinBox:hover, QComboBox:hover { border-color: $CARD_BORDER_HOVER; }
QLineEdit:focus, QSpinBox:focus, QComboBox:focus, QPlainTextEdit:focus {
    border-color: $ACCENT_BORDER;
}
QLineEdit:disabled, QSpinBox:disabled, QComboBox:disabled {
    color: $FG_35;
    background: rgba(255, 255, 255, 5);
    border-color: rgba(255, 255, 255, 16);
}
QComboBox { padding-right: 26px; }
QComboBox::drop-down { width: 24px; border: 0; background: transparent; }
QComboBox::down-arrow { width: 9px; height: 9px; }
QSpinBox::up-button, QSpinBox::down-button {
    width: 16px;
    border: 0;
    background: transparent;
}
QSpinBox::up-arrow, QSpinBox::down-arrow { width: 7px; height: 7px; }

QLabel#fieldLabel { padding-left: 2px; }
QPlainTextEdit#tipsBox {
    background: $SURFACE_INSET;
    border: 1px solid $HAIRLINE;
    border-radius: 12px;
    padding: 10px 12px;
    color: $FG_60;
    font-size: 12px;
}

/* ---- segmented control (radio groups) ---- */
QFrame#segmented {
    background: rgba(255, 255, 255, 8);
    border: 1px solid $HAIRLINE;
    border-radius: 12px;
}
QRadioButton {
    background: transparent;
    border: 1px solid transparent;
    border-radius: 9px;
    padding: 5px 14px;
    min-height: 16px;
    color: $FG_60;
    font-size: 12px;
    font-weight: 600;
}
QRadioButton::indicator { width: 0; height: 0; }
QRadioButton:hover { background: rgba(255, 255, 255, 15); color: $FG; }
QRadioButton:checked {
    background: $ACCENT_FILL;
    border-color: $ACCENT_BORDER;
    color: $FG;
}
QRadioButton:disabled { color: $FG_35; }
QRadioButton:checked:disabled {
    background: rgba(99, 102, 241, 26);
    border-color: rgba(99, 102, 241, 70);
    color: $FG_45;
}

/* ---- tabs ---- */
QTabWidget::pane { border: 0; background: transparent; }
QTabWidget::tab-bar { alignment: left; }
QTabBar { background: transparent; }
QTabBar::tab {
    background: transparent;
    border: 1px solid transparent;
    border-radius: 10px;
    padding: 6px 16px;
    margin-right: 6px;
    color: $FG_60;
    font-size: 13px;
    font-weight: 600;
}
QTabBar::tab:hover:!selected { background: rgba(255, 255, 255, 13); color: $FG; }
QTabBar::tab:selected {
    background: $ACCENT_FILL;
    border-color: $ACCENT_BORDER;
    color: $FG;
}

/* ---- tables ---- */
QTableWidget {
    background: transparent;
    alternate-background-color: rgba(255, 255, 255, 5);
    border: 1px solid $HAIRLINE;
    border-radius: 12px;
    color: $FG_80;
    gridline-color: transparent;
    selection-background-color: $SELECTION;
    selection-color: $FG;
}
QTableWidget::item { padding: 5px 8px; border: 0; }
QHeaderView::section {
    background: transparent;
    border: 0;
    border-bottom: 1px solid $HAIRLINE;
    padding: 6px 8px;
    color: $FG_45;
    font-size: 11px;
    font-weight: 600;
}
QTableCornerButton::section { background: transparent; border: 0; }

/* ---- lists ---- */
QListWidget {
    background: rgba(255, 255, 255, 5);
    border: 1px solid $HAIRLINE;
    border-radius: 12px;
    color: $FG_70;
    padding: 4px;
}
QListWidget::item { padding: 6px 10px; border-radius: 8px; }
QListWidget::item:hover { background: rgba(255, 255, 255, 10); }
QListWidget::item:selected { background: $ACCENT_FILL; color: $FG; }

/* ---- progress ---- */
QProgressBar {
    background: rgba(255, 255, 255, 13);
    border: 0;
    border-radius: 7px;
    min-height: 14px;
    max-height: 14px;
    color: $FG_60;
    font-size: 10px;
    text-align: center;
}
QProgressBar::chunk { background: $ACCENT_LINE; border-radius: 7px; }
QProgressBar:disabled { background: rgba(255, 255, 255, 10); color: $FG_45; }
QProgressBar::chunk:disabled { background: rgba(255, 255, 255, 30); }

/* ---- scrollbars ---- */
QScrollBar:vertical { background: transparent; width: 10px; margin: 2px; }
QScrollBar::handle:vertical {
    background: $SCROLL_THUMB;
    border-radius: 5px;
    min-height: 28px;
}
QScrollBar::handle:vertical:hover { background: $SCROLL_THUMB_HOVER; }
QScrollBar:horizontal { background: transparent; height: 10px; margin: 2px; }
QScrollBar::handle:horizontal {
    background: $SCROLL_THUMB;
    border-radius: 5px;
    min-width: 28px;
}
QScrollBar::handle:horizontal:hover { background: $SCROLL_THUMB_HOVER; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; }
QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }

/* ---- menus and message boxes ---- */
QMenu {
    background: $SURFACE_RAISED;
    border: 1px solid $CARD_BORDER;
    border-radius: 12px;
    padding: 6px;
    color: $FG_80;
}
QMenu::item { padding: 7px 16px; border-radius: 8px; }
QMenu::item:selected { background: $ACCENT_FILL; color: $FG; }
QMenu::separator { height: 1px; background: $HAIRLINE; margin: 5px 8px; }
QMenu::indicator { width: 12px; height: 12px; }
QMessageBox { background: $SURFACE; }
QMessageBox QLabel { color: $FG_80; }

/* ---- text browsers ---- */
QTextBrowser, QTextEdit {
    background: transparent;
    border: 0;
    color: $FG_70;
    selection-background-color: $SELECTION;
    selection-color: $FG;
}
"""


def stylesheet() -> str:
    """Return the full application style sheet with tokens substituted."""
    values = {
        name: value
        for name, value in globals().items()
        if name.isupper() and isinstance(value, str)
    }
    return Template(_QSS).substitute(values)


def _palette() -> QPalette:
    palette = QPalette()
    palette.setColor(QPalette.ColorRole.Window, QColor(PAGE))
    palette.setColor(QPalette.ColorRole.WindowText, QColor(255, 255, 255, 179))
    palette.setColor(QPalette.ColorRole.Base, QColor(SURFACE_INSET))
    palette.setColor(QPalette.ColorRole.AlternateBase, QColor(SURFACE))
    palette.setColor(QPalette.ColorRole.Text, QColor(255, 255, 255))
    palette.setColor(QPalette.ColorRole.Button, QColor(SURFACE_RAISED))
    palette.setColor(QPalette.ColorRole.ButtonText, QColor(255, 255, 255, 179))
    palette.setColor(QPalette.ColorRole.ToolTipBase, QColor(SURFACE_RAISED))
    palette.setColor(QPalette.ColorRole.ToolTipText, QColor(255, 255, 255))
    palette.setColor(QPalette.ColorRole.Highlight, QColor(99, 102, 241, 128))
    palette.setColor(QPalette.ColorRole.HighlightedText, QColor(255, 255, 255))
    palette.setColor(QPalette.ColorRole.PlaceholderText, QColor(255, 255, 255, 89))
    palette.setColor(QPalette.ColorRole.Link, QColor(ACCENT_SOFT))
    disabled = QPalette.ColorGroup.Disabled
    palette.setColor(disabled, QPalette.ColorRole.WindowText, QColor(255, 255, 255, 89))
    palette.setColor(disabled, QPalette.ColorRole.Text, QColor(255, 255, 255, 89))
    palette.setColor(disabled, QPalette.ColorRole.ButtonText, QColor(255, 255, 255, 89))
    palette.setColor(disabled, QPalette.ColorRole.Base, QColor(SURFACE))
    palette.setColor(disabled, QPalette.ColorRole.Button, QColor(SURFACE))
    palette.setColor(disabled, QPalette.ColorRole.Window, QColor(PAGE))
    return palette


_THEME_PROPERTY = "ftpserverTheme"


def ui_font(point_size: float = 9.0) -> QFont:
    """Return the UI font with every fallback family available to Qt."""
    font = QFont()
    font.setFamilies(list(FONT_UI_FAMILIES))
    font.setPointSizeF(point_size)
    return font


def mono_font(point_size: float = 9.0) -> QFont:
    """Return the monospace font used for addresses and log lines."""
    font = QFont()
    font.setFamilies(list(FONT_MONO_FAMILIES))
    font.setPointSizeF(point_size)
    return font


def apply_theme(app: QApplication | None = None) -> None:
    """Install the design system on the running application (idempotent)."""
    application = app or QApplication.instance()
    if not isinstance(application, QApplication):
        return
    if application.property(_THEME_PROPERTY):
        return
    application.setStyle("Fusion")
    application.setPalette(_palette())
    application.setStyleSheet(stylesheet())
    application.setFont(ui_font())
    application.setProperty(_THEME_PROPERTY, True)


class GlowBackground(QWidget):
    """Page surface: flat #0a0a0a with one indigo glow bleeding from the top."""

    def paintEvent(self, event: QPaintEvent) -> None:
        del event
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.fillRect(self.rect(), QColor(PAGE))
        radius = max(self.width() * 0.85, 560.0)
        gradient = QRadialGradient(QPointF(self.width() / 2.0, 0.0), radius)
        gradient.setColorAt(0.0, QColor(99, 102, 241, 38))
        gradient.setColorAt(0.55, QColor(99, 102, 241, 12))
        gradient.setColorAt(1.0, QColor(99, 102, 241, 0))
        painter.fillRect(QRectF(0.0, 0.0, float(self.width()), radius), gradient)


class Card(QFrame):
    """Rounded surface with an optional title row and header actions."""

    def __init__(
        self,
        title: str = "",
        caption: str = "",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("card")
        self._body = QVBoxLayout(self)
        self._body.setContentsMargins(20, 16, 20, 20)
        self._body.setSpacing(12)
        self._header: QHBoxLayout | None = None
        if not (title or caption):
            return
        self._header = QHBoxLayout()
        self._header.setSpacing(12)
        text_column = QVBoxLayout()
        text_column.setSpacing(2)
        if title:
            title_label = QLabel(title, self)
            title_label.setObjectName("cardTitle")
            text_column.addWidget(title_label)
        if caption:
            caption_label = QLabel(caption, self)
            caption_label.setObjectName("cardCaption")
            caption_label.setWordWrap(True)
            text_column.addWidget(caption_label)
        self._header.addLayout(text_column, 1)
        self._body.addLayout(self._header)

    def add_header_action(self, widget: QWidget) -> None:
        """Append a control to the right edge of the title row."""
        if self._header is None:
            raise RuntimeError("该卡片没有标题行，无法添加操作按钮")
        self._header.addWidget(widget, 0)

    def add(self, widget: QWidget, stretch: int = 0) -> None:
        self._body.addWidget(widget, stretch)

    def add_layout(self, layout: QHBoxLayout | QVBoxLayout, stretch: int = 0) -> None:
        self._body.addLayout(layout, stretch)

    def add_stretch(self) -> None:
        """Push the card content to the top so short cards stay compact."""
        self._body.addStretch(1)


class ToggleSwitch(QAbstractButton):
    """Compact on/off switch matching the reference switch tokens."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.setFixedSize(42, 24)

    def sizeHint(self) -> QSize:
        return QSize(42, 24)

    def paintEvent(self, event: QPaintEvent) -> None:
        del event
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        track = QRectF(0.5, 0.5, self.width() - 1.0, self.height() - 1.0)
        radius = track.height() / 2.0
        checked = self.isChecked()
        if checked:
            painter.setPen(QPen(QColor(129, 140, 248, 179), 1.0))
            painter.setBrush(QColor(99, 102, 241, 122 if self.isEnabled() else 60))
        else:
            painter.setPen(QPen(QColor(255, 255, 255, 38), 1.0))
            painter.setBrush(QColor(255, 255, 255, 20))
        painter.drawRoundedRect(track, radius, radius)

        diameter = track.height() - 6.0
        left = track.right() - diameter - 3.0 if checked else track.left() + 3.0
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(255, 255, 255, 255 if checked else 168))
        painter.drawEllipse(QRectF(left, track.top() + 3.0, diameter, diameter))

        if self.hasFocus():
            painter.setPen(QPen(QColor(99, 102, 241, 122), 1.0))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(track.adjusted(-0.5, -0.5, 0.5, 0.5), radius + 1, radius + 1)
