"""啟動畫面：顯示 assets/splash.jpg 至少 SPLASH_MIN_SECONDS 秒。

圖片下方原本畫好的進度條會改成動畫 (在顯示時間內從 0% 跑到 100%)，
左下角的版本文字會換成程式實際的版本號。
"""

from __future__ import annotations

import time
from pathlib import Path

from PyQt6.QtCore import QRectF, Qt, QTimer
from PyQt6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPixmap
from PyQt6.QtWidgets import QApplication, QSplashScreen

from . import __version__

SPLASH_IMAGE = Path(__file__).with_name("assets") / "splash.jpg"
SPLASH_MIN_SECONDS = 5.0

# 以下座標以 1600 × 893 的 splash.jpg 為基準，實際使用時依比例換算
_REF_W, _REF_H = 1600, 893
_BAR = (86, 784, 1513, 792)  # 進度條填色區
_BAR_ERASE = (85, 783, 1516, 794)  # 清掉圖片原本畫好的進度
_TRACK = QColor(5, 17, 34)
_FILL_FROM, _FILL_TO = QColor(57, 139, 251), QColor(65, 221, 210)
_VERSION_RECT = (10, 852, 220, 888)
_VERSION_BG = QColor(6, 17, 35)
_VERSION_FG = QColor(150, 160, 176)


def _scaled(rect: tuple[int, int, int, int], sx: float, sy: float) -> QRectF:
    x0, y0, x1, y1 = rect
    return QRectF(x0 * sx, y0 * sy, (x1 - x0) * sx, (y1 - y0) * sy)


class Splash(QSplashScreen):
    def __init__(self, pm: QPixmap, seconds: float = SPLASH_MIN_SECONDS):
        super().__init__(pm, Qt.WindowType.WindowStaysOnTopHint)
        self.seconds = seconds
        self._t0 = time.monotonic()
        self._timer = QTimer(self)
        self._timer.timeout.connect(self.update)
        self._timer.start(33)

    def elapsed(self) -> float:
        return time.monotonic() - self._t0

    def remaining(self) -> float:
        return max(0.0, self.seconds - self.elapsed())

    def drawContents(self, p: QPainter) -> None:
        frac = min(self.elapsed() / self.seconds, 1.0)
        sx, sy = self.width() / _REF_W, self.height() / _REF_H
        bar = _scaled(_BAR, sx, sy)
        bar.setWidth(bar.width() * frac)
        if bar.width() <= 0:
            return
        grad = QLinearGradient(bar.left(), 0, _BAR[2] * sx, 0)
        grad.setColorAt(0, _FILL_FROM)
        grad.setColorAt(1, _FILL_TO)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(grad)
        r = bar.height() / 2
        p.drawRoundedRect(bar, r, r)

    def mousePressEvent(self, e) -> None:
        pass  # 不可點擊提前關閉：至少顯示 SPLASH_MIN_SECONDS 秒

    def finish(self, w) -> None:
        self._timer.stop()
        super().finish(w)


def make_splash() -> Splash | None:
    if not SPLASH_IMAGE.is_file():
        return None
    pm = QPixmap(str(SPLASH_IMAGE))
    if pm.isNull():
        return None
    sx, sy = pm.width() / _REF_W, pm.height() / _REF_H

    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.fillRect(_scaled(_BAR_ERASE, sx, sy), _TRACK)
    vr = _scaled(_VERSION_RECT, sx, sy)
    p.fillRect(vr, _VERSION_BG)
    font = QFont()
    font.setPixelSize(max(12, int(16 * sx)))
    p.setFont(font)
    p.setPen(_VERSION_FG)
    p.drawText(vr.adjusted(15 * sx, 0, 0, 0),
               Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, f"Version {__version__}")
    p.end()

    # 依螢幕大小決定顯示寬度 (Retina / 高 DPI 下以 devicePixelRatio 保持清晰)
    screen = QApplication.primaryScreen()
    avail = screen.availableGeometry().width() if screen else 1440
    target_w = min(900, int(avail * 0.62))
    pm.setDevicePixelRatio(pm.width() / target_w)
    return Splash(pm)
