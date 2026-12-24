"""视觉语言：冷峻的「仪表」风格。

石墨色文字、纸白卡面、1px 发丝线、等宽数字；没有渐变、没有光晕。
桌面上的任务是一枚哑光圆片：纯色填充 + 内圈发丝线 + 白色细字，
像放在桌面上的石子，而不是糖果。
"""
from __future__ import annotations

import colorsys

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

# ---------- 基础色 ----------
INK = QColor("#14181D")
INK_SOFT = QColor("#5E6774")
INK_FAINT = QColor("#98A2AD")

PAPER = QColor("#FFFFFF")
CANVAS = QColor("#F1F3F5")
SUNKEN = QColor("#F7F8FA")
LINE = QColor("#DFE3E8")
LINE_STRONG = QColor("#C2C9D2")

ACCENT = QColor("#27497A")
ACCENT_SOFT = QColor("#E9EFF6")
DANGER = QColor("#8A3F46")
DANGER_SOFT = QColor("#F8EFEF")
OK = QColor("#2E5B4A")

# 任务圆片的冷调色板：低饱和、偏深，白字清晰
BUBBLE_COLORS = [
    QColor("#39485A"),
    QColor("#2C5A69"),
    QColor("#3A5A4C"),
    QColor("#2E4A78"),
    QColor("#4A4463"),
    QColor("#6A3F45"),
    QColor("#2A3038"),
    QColor("#4A5E6E"),
]

# 圆片外围留白，同时作为透明窗口遮罩的余量
BUBBLE_PAD = 10

DISPLAY_FAMILY = "Microsoft YaHei UI"
BODY_FAMILY = "Microsoft YaHei UI"
MONO_FAMILY = "Consolas"


def init_fonts() -> None:
    """挑选本机可用的字体，保证换机器时不会退化成方块。"""
    global DISPLAY_FAMILY, BODY_FAMILY, MONO_FAMILY
    families = set(QFontDatabase.families())
    for candidate in ("HarmonyOS Sans SC", "思源黑体", "Microsoft YaHei UI"):
        if candidate in families:
            DISPLAY_FAMILY = candidate
            break
    for candidate in ("Microsoft YaHei UI", "Microsoft YaHei", "SimHei"):
        if candidate in families:
            BODY_FAMILY = candidate
            break
    for candidate in ("Cascadia Mono", "Consolas", "JetBrains Mono", "Courier New"):
        if candidate in families:
            MONO_FAMILY = candidate
            break


def _tuned(font: QFont, spacing: float = 0.0) -> QFont:
    if spacing:
        font.setLetterSpacing(QFont.AbsoluteSpacing, spacing)
    return font


def display_font(px: int, bold: bool = True) -> QFont:
    font = QFont(DISPLAY_FAMILY)
    font.setPixelSize(px)
    font.setBold(bold)
    font.setLetterSpacing(QFont.AbsoluteSpacing, 0.4)
    return font


def body_font(px: int, bold: bool = False) -> QFont:
    font = QFont(BODY_FAMILY)
    font.setPixelSize(px)
    font.setBold(bold)
    return font


def mono_font(px: int, bold: bool = False) -> QFont:
    """数字与元信息用等宽字体，读数更整齐。"""
    font = QFont(MONO_FAMILY)
    font.setPixelSize(px)
    font.setBold(bold)
    font.setLetterSpacing(QFont.AbsoluteSpacing, 0.2)
    return font


def label_font(px: int = 10) -> QFont:
    """小节标题：小字号、宽字距、弱色。"""
    font = QFont(BODY_FAMILY)
    font.setPixelSize(px)
    font.setBold(True)
    font.setLetterSpacing(QFont.AbsoluteSpacing, 1.6)
    return font


# ---------- 颜色工具 ----------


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
    return lerp_color(color, QColor(10, 13, 17, color.alpha()), -amount)


def with_alpha(color: QColor, alpha: int) -> QColor:
    out = QColor(color)
    out.setAlpha(max(0, min(255, alpha)))
    return out


def text_color_for(base: QColor) -> QColor:
    luma = 0.299 * base.red() + 0.587 * base.green() + 0.114 * base.blue()
    return INK if luma > 165 else QColor("#FFFFFF")


def is_cold(color: QColor) -> bool:
    """判断颜色是否属于这套冷调体系（旧版的糖果色会被判为否）。"""
    return color.lightnessF() <= 0.52 and color.hslSaturationF() <= 0.45


def distinct_color(used) -> QColor:
    """挑一个和已用颜色都拉得开的颜色：色板优先，用尽后按黄金角生成。"""
    keyed = set()
    for color in used:
        value = QColor(color) if isinstance(color, str) else color
        if isinstance(value, QColor) and value.isValid():
            keyed.add((value.red(), value.green(), value.blue()))
    for color in BUBBLE_COLORS:
        if (color.red(), color.green(), color.blue()) not in keyed:
            return QColor(color)
    index = len(keyed)
    while True:
        hue = (index * 137.508) % 360.0
        red, green, blue = colorsys.hls_to_rgb(hue / 360.0, 0.36, 0.30)
        candidate = QColor(round(red * 255), round(green * 255), round(blue * 255))
        if (candidate.red(), candidate.green(), candidate.blue()) not in keyed:
            return candidate
        index += 1


# ---------- 文本 ----------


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


# ---------- 绘制 ----------


def paint_shadow(
    painter: QPainter,
    rect: QRectF,
    radius: float,
    spread: float = 18.0,
    alpha: int = 30,
) -> None:
    """中性冷灰的多层柔和投影，比糖果风的投影更薄、更远。"""
    painter.save()
    painter.setPen(Qt.NoPen)
    layers = max(1, int(spread))
    for i in range(layers):
        grow = (i + 1) * (spread / layers)
        layer_alpha = int(alpha * (1.0 - i / layers) ** 2 / layers * 3)
        if layer_alpha <= 0:
            continue
        painter.setBrush(QColor(17, 21, 26, layer_alpha))
        painter.drawRoundedRect(
            rect.adjusted(-grow * 0.6, -grow * 0.2, grow * 0.6, grow * 1.0),
            radius + grow * 0.5,
            radius + grow * 0.5,
        )
    painter.restore()


def paint_bubble(
    painter: QPainter,
    center: QPointF,
    radius: float,
    base: QColor,
    text: str = "",
    hover: float = 0.0,
    press: float = 0.0,
    detail: float = 1.0,
    pad: float = BUBBLE_PAD,
    font_px: int = 0,
) -> None:
    """画一枚哑光圆片；detail 控制文字与发丝线的显现程度。"""
    detail = max(0.0, min(1.0, detail))
    painter.save()
    painter.setRenderHint(QPainter.Antialiasing, True)
    cx, cy = center.x(), center.y()

    # 1. 贴桌面的淡影
    if radius >= 12:
        shadow_radius = radius + min(pad, 6.0) * 0.6
        shadow = QRadialGradient(QPointF(cx, cy + radius * 0.42), shadow_radius)
        shadow.setColorAt(0.62, QColor(17, 21, 26, int(30 * detail)))
        shadow.setColorAt(1.0, QColor(17, 21, 26, 0))
        painter.setPen(Qt.NoPen)
        painter.setBrush(shadow)
        painter.drawEllipse(
            QPointF(cx, cy + radius * 0.42),
            shadow_radius * 0.98,
            shadow_radius * 0.9,
        )

    # 2. 哑光圆片本体：纯色，按压时压暗
    fill = shade(base, -0.09 * press + 0.05 * hover)
    painter.setBrush(fill)
    painter.setPen(Qt.NoPen)
    painter.drawEllipse(QPointF(cx, cy), radius, radius)

    # 3. 内圈发丝线：小圆点阶段自动省略
    if radius >= 11 and detail > 0.01:
        painter.setBrush(Qt.NoBrush)
        painter.setPen(QPen(QColor(255, 255, 255, int(42 * detail)), 1.0))
        painter.drawEllipse(QPointF(cx, cy), radius - 1.6, radius - 1.6)

    # 4. 悬停外环
    if hover > 0.01 and detail > 0.01:
        painter.setBrush(Qt.NoBrush)
        painter.setPen(
            QPen(with_alpha(shade(base, 0.42), int(190 * hover * detail)), 1.6)
        )
        painter.drawEllipse(QPointF(cx, cy), radius + 3.4, radius + 3.4)

    if detail <= 0.01 or radius < 13:
        painter.restore()
        return

    # 5. 白色细字
    if text:
        font_size = font_px or max(10, int(radius * 0.30))
        font = _tuned(body_font(font_size, True), 0.3)
        lines = wrap_text(text, font, radius * 1.42, 3)
        if lines:
            clip = QPainterPath()
            clip.addEllipse(center, radius * 0.84, radius * 0.84)
            painter.setClipPath(clip)
            painter.setOpacity(detail)
            painter.setFont(font)
            metrics = QFontMetricsF(font)
            line_height = metrics.height() * 1.02
            top = cy - line_height * len(lines) / 2 + metrics.ascent()
            painter.setPen(QColor(255, 255, 255, 226))
            for i, line in enumerate(lines):
                width = metrics.horizontalAdvance(line)
                painter.drawText(QPointF(cx - width / 2, top + i * line_height), line)
    painter.restore()
