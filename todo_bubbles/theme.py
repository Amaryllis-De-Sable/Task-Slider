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
)

# ---------- 基础色：纸白 + 炭黑字 + 靛蓝点缀 ----------
INK = QColor("#212428")
INK_SOFT = QColor("#5A6068")
INK_FAINT = QColor("#9298A1")

PAPER = QColor("#FFFFFF")
CANVAS = QColor("#F6F6F4")
SUNKEN = QColor("#FAFAF8")
LINE = QColor("#E3E4E0")
LINE_STRONG = QColor("#C7C9C4")

ACCENT = QColor("#2F4FB8")
ACCENT_SOFT = QColor("#E9EDFB")
DANGER = QColor("#B33A2B")
DANGER_SOFT = QColor("#FBEEEC")
OK = QColor("#1E8672")

# 任务方块：八种有生气但不刺眼的颜色，白字清晰
BUBBLE_COLORS = [
    QColor("#D95B43"),  # 珊瑚
    QColor("#D08A2C"),  # 琥珀
    QColor("#6B9A46"),  # 苔绿
    QColor("#2F8FBF"),  # 青蓝
    QColor("#4A63B5"),  # 靛蓝
    QColor("#C97A45"),  # 杏橘
    QColor("#7C67B8"),  # 紫罗兰
    QColor("#3E8F7E"),  # 松绿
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
    return INK if luma > 150 else QColor("#FFFFFF")


def is_palette_color(color: QColor) -> bool:
    """判断颜色是否属于当前这套色板（旧的灰调、糖果色都会被判为否）。"""
    return (
        0.38 <= color.lightnessF() <= 0.62
        and color.hslSaturationF() >= 0.30
    )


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
        red, green, blue = colorsys.hls_to_rgb(hue / 360.0, 0.47, 0.42)
        candidate = QColor(round(red * 255), round(green * 255), round(blue * 255))
        if (candidate.red(), candidate.green(), candidate.blue()) not in keyed:
            return candidate
        index += 1


# ---------- 文本 ----------


def _tokens(text: str) -> list[str]:
    """切成「一个汉字」或「一个英文/数字串」；`-1224` 这种日期后缀作为一个整体。"""
    word_chars = set("_.:/+'#")
    tokens: list[str] = []
    index = 0
    length = len(text)
    while index < length:
        char = text[index]
        if char.isascii() and (char.isalnum() or char in word_chars):
            end = index + 1
            while end < length:
                nxt = text[end]
                if nxt.isascii() and (nxt.isalnum() or nxt in word_chars):
                    end += 1
                    continue
                break
            tokens.append(text[index:end])
            index = end
            continue
        if (
            char == "-"
            and index + 1 < length
            and text[index + 1].isascii()
            and text[index + 1].isdigit()
        ):
            end = index + 1
            while end < length and text[end].isascii() and text[end].isdigit():
                end += 1
            tokens.append(text[index:end])
            index = end
            continue
        tokens.append(char)
        index += 1
    return tokens


def wrap_text(text: str, font: QFont, max_width: float, max_lines: int) -> list[str]:
    """按 token 换行：中文逐字，英文单词整体不拆；超出行数补省略号。"""
    metrics = QFontMetricsF(font)
    lines: list[str] = []
    current = ""

    def push() -> bool:
        lines.append(current)
        return len(lines) >= max_lines

    for token in _tokens(text):
        if token == chr(10):
            if push():
                break
            current = ""
            continue
        if not current or metrics.horizontalAdvance(current + token) <= max_width:
            current += token
            continue
        if metrics.horizontalAdvance(token) <= max_width:
            if push():
                break
            current = token
            continue
        # 单个 token 本身就超宽（超长英文串），只能逐字拆
        for char in token:
            if current and metrics.horizontalAdvance(current + char) > max_width:
                if push():
                    break
                current = ""
            current += char
        if len(lines) >= max_lines:
            break

    if len(lines) < max_lines:
        lines.append(current)
        current = ""

    # 避免最后一行只剩一个字：从上借一个字下来
    if (
        len(lines) >= 2
        and len(lines[-1]) == 1
        and len(lines[-2]) > 2
    ):
        moved = lines[-2][-1] + lines[-1]
        if metrics.horizontalAdvance(moved) <= max_width:
            lines[-2] = lines[-2][:-1]
            lines[-1] = moved

    # 还有剩余内容：最后一行加省略号，只补齐末尾
    if current:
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
    """画一枚尖角方块；radius 是半边长，detail 控制文字与发丝线的显现程度。"""
    detail = max(0.0, min(1.0, detail))
    painter.save()
    painter.setRenderHint(QPainter.Antialiasing, True)
    cx, cy = center.x(), center.y()
    half = radius
    rect = QRectF(cx - half, cy - half, half * 2.0, half * 2.0)

    # 1. 贴桌面的一层硬投影（尖角风格不用柔和光晕）
    if radius >= 12:
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(17, 21, 26, int(22 * detail)))
        painter.drawRect(rect.translated(0, 4.0))
        painter.setBrush(QColor(17, 21, 26, int(14 * detail)))
        painter.drawRect(rect.translated(0, 7.0))

    # 2. 纯色方块本体
    fill = shade(base, -0.09 * press + 0.05 * hover)
    ink = text_color_for(fill)
    painter.setBrush(fill)
    painter.setPen(Qt.NoPen)
    painter.drawRect(rect)

    # 3. 内圈发丝线：小方块阶段自动省略
    if radius >= 11 and detail > 0.01:
        painter.setBrush(Qt.NoBrush)
        painter.setPen(QPen(with_alpha(ink, int(34 * detail)), 1.0))
        painter.drawRect(rect.adjusted(1.5, 1.5, -1.5, -1.5))

    # 4. 悬停外框
    if hover > 0.01 and detail > 0.01:
        painter.setBrush(Qt.NoBrush)
        painter.setPen(
            QPen(with_alpha(shade(base, 0.45), int(200 * hover * detail)), 1.4)
        )
        painter.drawRect(rect.adjusted(-3.2, -3.2, 3.2, 3.2))

    if detail <= 0.01 or radius < 13:
        painter.restore()
        return

    # 5. 白色细字
    if text:
        font_size = font_px or max(10, int(radius * 0.29))
        font = _tuned(body_font(font_size, True), 0.3)
        lines = wrap_text(text, font, half * 1.84, 3)
        if lines:
            clip = QPainterPath()
            clip.addRect(rect.adjusted(2.5, 2.5, -2.5, -2.5))
            painter.setClipPath(clip)
            painter.setOpacity(detail)
            painter.setFont(font)
            metrics = QFontMetricsF(font)
            line_height = metrics.height() * 1.02
            top = cy - line_height * len(lines) / 2 + metrics.ascent()
            painter.setPen(with_alpha(ink, 235))
            for i, line in enumerate(lines):
                width = metrics.horizontalAdvance(line)
                painter.drawText(QPointF(cx - width / 2, top + i * line_height), line)
    painter.restore()
