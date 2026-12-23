"""视觉语言：糖果工坊配色 + 程序化绘制的果冻球。

所有界面元素都由 QPainter 现场绘制，不依赖任何图片资源，
因此在打包或换机器时不会出现素材丢失的问题。
"""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontDatabase,
    QFontMetricsF,
    QPainter,
    QPainterPath,
    QPen,
    QRadialGradient,
)

INK = QColor("#3B2230")
INK_SOFT = QColor("#8A6C74")
CREAM = QColor("#FFF4E4")
CARD = QColor("#FFFCF6")
CARD_INNER = QColor("#FFF8EC")
CARD_EDGE = QColor("#ECD3BB")
PINK = QColor("#FF7C9C")
PINK_DEEP = QColor("#E4577F")
PINK_SOFT = QColor("#FFD3DF")
MINT = QColor("#54D6B7")
MINT_DEEP = QColor("#2FAE92")
TANGERINE = QColor("#FFB347")
LEMON = QColor("#FFD94A")
GRAPE = QColor("#A78BFA")
BLUEBERRY = QColor("#63A9FF")
PEACH = QColor("#FF8F66")
SKY = QColor("#7BD3F7")

CANDY_COLORS = [PINK, TANGERINE, MINT, BLUEBERRY, GRAPE, LEMON, PEACH, SKY]


def distinct_color(used: set[str]) -> QColor:
    """挑一个还没被用过的糖果色；色板用尽后按黄金角生成新的颜色。"""
    used = {value.lower() for value in used}
    for color in CANDY_COLORS:
        if color.name().lower() not in used:
            return QColor(color)
    hues: list[float] = []
    for value in used:
        color = QColor(value)
        if not color.isValid():
            continue
        hue = color.hsvHueF()
        if hue >= 0.0:
            hues.append(hue)
    limit = min(0.045, 0.7 / max(1, len(hues)))
    hue = 0.11
    best: QColor | None = None
    best_gap = -1.0
    for _ in range(240):
        candidate = QColor.fromHsvF(hue, 0.52, 0.97)
        if candidate.name().lower() not in used:
            gap = min(
                (min(abs(hue - other), 1.0 - abs(hue - other)) for other in hues),
                default=1.0,
            )
            if gap >= limit:
                return candidate
            if gap > best_gap:
                best_gap = gap
                best = candidate
        hue = (hue + 0.381966011) % 1.0
    return best or QColor.fromHsvF(hue, 0.52, 0.97)


# 果冻球外围光晕留白，同时作为透明窗口遮罩的余量
BUBBLE_PAD = 14

DISPLAY_FAMILY = "幼圆"
BODY_FAMILY = "Microsoft YaHei UI"


def init_fonts() -> None:
    """挑选本机可用的字体，保证换机器时不会退化成方块。"""
    global DISPLAY_FAMILY, BODY_FAMILY
    families = set(QFontDatabase.families())
    for candidate in ("幼圆", "华文琥珀", "Microsoft YaHei UI"):
        if candidate in families:
            DISPLAY_FAMILY = candidate
            break
    for candidate in ("Microsoft YaHei UI", "Microsoft YaHei", "SimSun"):
        if candidate in families:
            BODY_FAMILY = candidate
            break


def display_font(px: int, bold: bool = True) -> QFont:
    font = QFont(DISPLAY_FAMILY)
    font.setPixelSize(px)
    font.setBold(bold)
    return font


def body_font(px: int, bold: bool = False) -> QFont:
    font = QFont(BODY_FAMILY)
    font.setPixelSize(px)
    font.setBold(bold)
    return font


def lerp_color(a: QColor, b: QColor, t: float) -> QColor:
    t = max(0.0, min(1.0, t))
    return QColor(
        round(a.red() + (b.red() - a.red()) * t),
        round(a.green() + (b.green() - a.green()) * t),
        round(a.blue() + (b.blue() - a.blue()) * t),
        round(a.alpha() + (b.alpha() - a.alpha()) * t),
    )


def shade(color: QColor, amount: float) -> QColor:
    """amount > 0 提亮，amount < 0 压暗。"""
    if amount >= 0:
        return lerp_color(color, QColor(255, 255, 255, 255), amount)
    return lerp_color(color, QColor(42, 20, 32, color.alpha()), -amount)


def with_alpha(color: QColor, alpha: int) -> QColor:
    out = QColor(color)
    out.setAlpha(max(0, min(255, alpha)))
    return out


def text_color_for(base: QColor) -> QColor:
    luma = 0.299 * base.red() + 0.587 * base.green() + 0.114 * base.blue()
    return INK if luma > 140 else QColor("#FFFBF3")


def wrap_text(text: str, font: QFont, max_width: float, max_lines: int) -> list[str]:
    """按字符换行（适合中文），超出行数时在末尾补省略号。"""
    metrics = QFontMetricsF(font)
    lines: list[str] = []
    current = ""
    index = 0
    length = len(text)
    while index < length:
        char = text[index]
        if char == "\n":
            lines.append(current)
            current = ""
            index += 1
            if len(lines) >= max_lines:
                break
            continue
        if not current or metrics.horizontalAdvance(current + char) <= max_width:
            current += char
            index += 1
        else:
            lines.append(current)
            current = ""
            if len(lines) >= max_lines:
                break
    if len(lines) < max_lines and current:
        lines.append(current)
        current = ""
    if current or index < length:
        if not lines:
            lines = [""]
        last = lines[-1]
        while last and metrics.horizontalAdvance(last + "…") > max_width:
            last = last[:-1]
        lines[-1] = last + "…"
    return lines


def paint_soft_shadow(
    painter: QPainter,
    rect: QRectF,
    radius: float,
    spread: float = 12.0,
    alpha: int = 46,
) -> None:
    """用多层低透明度圆角矩形模拟柔和投影（窗口本身支持逐像素透明）。"""
    painter.save()
    painter.setPen(Qt.NoPen)
    layers = max(1, int(spread))
    for i in range(layers):
        grow = (i + 1) * (spread / layers)
        layer_alpha = int(alpha * (1.0 - i / layers) ** 2 / layers * 3)
        if layer_alpha <= 0:
            continue
        painter.setBrush(QColor(52, 27, 38, layer_alpha))
        painter.drawRoundedRect(
            rect.adjusted(-grow, -grow * 0.55, grow, grow * 1.05),
            radius + grow * 0.6,
            radius + grow * 0.6,
        )
    painter.restore()


def paint_jelly(
    painter: QPainter,
    center: QPointF,
    radius: float,
    base: QColor,
    text: str = "",
    hover: float = 0.0,
    press: float = 0.0,
    glow: float = 1.0,
    pad: float = BUBBLE_PAD,
    font_px: int = 0,
    detail: float = 1.0,
) -> None:
    """画一颗有体积感的果冻球；detail 控制光晕/光泽/文字的显现程度。"""
    detail = max(0.0, min(1.0, detail))
    painter.save()
    painter.setRenderHint(QPainter.Antialiasing, True)
    cx, cy = center.x(), center.y()

    # 1. 外圈彩色光晕（遮罩边界处自然衰减到 0）
    glow_alpha = (44 + 30 * hover + 46 * press) * glow * detail
    if glow_alpha > 0.5:
        halo = QRadialGradient(QPointF(cx, cy), radius + pad)
        halo.setColorAt(0.58, with_alpha(base, int(glow_alpha)))
        halo.setColorAt(1.0, with_alpha(base, 0))
        painter.setPen(Qt.NoPen)
        painter.setBrush(halo)
        painter.drawEllipse(QPointF(cx, cy), radius + pad, radius + pad)

    # 2. 底部软阴影
    if detail > 0.01:
        painter.save()
        painter.setOpacity(detail)
        shadow = QRadialGradient(QPointF(cx, cy + radius * 0.2), (radius + pad) * 0.94)
        shadow.setColorAt(0.5, QColor(45, 20, 31, 58))
        shadow.setColorAt(1.0, QColor(45, 20, 31, 0))
        painter.setPen(Qt.NoPen)
        painter.setBrush(shadow)
        painter.drawEllipse(
            QPointF(cx, cy + radius * 0.2),
            (radius + pad) * 0.94,
            (radius + pad) * 0.94,
        )
        painter.restore()

    # 3. 球体本体：左上受光、右下加深
    ball = QRadialGradient(QPointF(cx - radius * 0.34, cy - radius * 0.42), radius * 1.5)
    ball.setColorAt(0.0, shade(base, 0.56))
    ball.setColorAt(0.34, shade(base, 0.14))
    ball.setColorAt(0.74, base)
    ball.setColorAt(1.0, shade(base, -0.24))
    painter.setBrush(ball)
    painter.setPen(Qt.NoPen)
    painter.drawEllipse(QPointF(cx, cy), radius, radius)

    # 4. 深色收边 + 顶部内高光弧
    painter.setBrush(Qt.NoBrush)
    painter.setPen(QPen(with_alpha(shade(base, -0.42), 110), max(1.0, radius * 0.025)))
    painter.drawEllipse(QPointF(cx, cy), radius - 0.8, radius - 0.8)
    if detail <= 0.01:
        painter.restore()
        return
    painter.setPen(QPen(QColor(255, 255, 255, int(120 * detail)), max(1.2, radius * 0.045)))
    inset = radius * 0.085
    painter.drawArc(
        QRectF(cx - radius + inset, cy - radius + inset, (radius - inset) * 2, (radius - inset) * 2),
        38 * 16,
        108 * 16,
    )

    # 5. 倾斜的果冻高光
    painter.save()
    painter.setOpacity(detail)
    painter.translate(cx - radius * 0.3, cy - radius * 0.44)
    painter.rotate(-24)
    gloss = QRadialGradient(QPointF(0, 0), radius * 0.52)
    gloss.setColorAt(0.0, QColor(255, 255, 255, 222))
    gloss.setColorAt(0.62, QColor(255, 255, 255, 88))
    gloss.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setBrush(gloss)
    painter.setPen(Qt.NoPen)
    painter.drawEllipse(QPointF(0, 0), radius * 0.44, radius * 0.27)
    painter.restore()

    # 6. 小亮点
    painter.setOpacity(detail)
    painter.setBrush(QColor(255, 255, 255, 195))
    painter.setPen(Qt.NoPen)
    painter.drawEllipse(QPointF(cx - radius * 0.47, cy - radius * 0.38), radius * 0.07, radius * 0.07)

    # 7. 球内文字
    if text:
        font_size = font_px or max(9, int(radius * 0.31))
        font = body_font(font_size, True)
        lines = wrap_text(text, font, radius * 1.34, 3)
        if lines:
            clip = QPainterPath()
            clip.addEllipse(center, radius * 0.83, radius * 0.83)
            painter.setClipPath(clip)
            painter.setOpacity(detail)
            painter.setFont(font)
            metrics = QFontMetricsF(font)
            line_height = metrics.height() * 0.99
            top = cy - line_height * len(lines) / 2 + metrics.ascent()
            text_color = text_color_for(base)
            for i, line in enumerate(lines):
                width = metrics.horizontalAdvance(line)
                x = cx - width / 2
                y = top + i * line_height
                painter.setPen(with_alpha(QColor(255, 252, 244), 105))
                painter.drawText(QPointF(x, y + 1.0), line)
                painter.setPen(text_color)
                painter.drawText(QPointF(x, y), line)

    # 8. 悬停时的白色呼吸环
    if hover > 0.01:
        painter.setBrush(Qt.NoBrush)
        painter.setPen(QPen(QColor(255, 255, 255, int(150 * hover * detail)), 2.0))
        painter.drawEllipse(QPointF(cx, cy), radius + 3.6, radius + 3.6)

    painter.restore()
