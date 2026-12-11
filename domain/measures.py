"""把毫米/厘米两种尺面的实测深度归一成整数毫米。

无论接班人拿哪把尺（8 毫米或 0.8 厘米、12 毫米或 1.2 厘米），
解析结果都是同一个规范毫米值，便于引到同一条当季手册条目。
"""
import re

# 阿拉伯数字 + 小数，允许全角小数点与单位两侧空白。
_ARABIC = re.compile(r"(\d+(?:[.．]\d+)?)\s*(毫米|厘米|mm|cm)", re.IGNORECASE)
# 中文数字（含“点”小数）+ 中文单位。
_CHINESE = re.compile(r"([零〇一二两三四五六七八九十百千点.．]+)\s*(毫米|厘米)")
_CN_DIGITS = {"零": 0, "〇": 0, "一": 1, "二": 2, "两": 2, "三": 3, "四": 4,
              "五": 5, "六": 6, "七": 7, "八": 8, "九": 9}


def _chinese_number(text):
    if any(mark in text for mark in ("点", ".", "．")):
        whole, fractional = re.split(r"[点.．]", text, 1)
        value = float(_chinese_whole(whole))
        fraction = "".join(str(_CN_DIGITS[char]) for char in fractional if char in _CN_DIGITS)
        if fraction:
            value += float("0." + fraction)
        return value
    return float(_chinese_whole(text))


def _chinese_whole(text):
    total, section, number = 0, 0, 0
    for char in text:
        if char in _CN_DIGITS:
            number = _CN_DIGITS[char]
        elif char == "十":
            section += (number or 1) * 10
            number = 0
        elif char == "百":
            section += (number or 1) * 100
            number = 0
        elif char == "千":
            section += (number or 1) * 1000
            number = 0
    return total + section + number


def _to_millimeters(value, unit):
    normalized = unit.lower()
    if normalized in ("厘米", "cm"):
        return value * 10.0
    return value


def parse_depths(text):
    """返回文本中出现的深度（规范为整数毫米），未出现深度时为空列表。"""
    depths = []
    for match in _ARABIC.finditer(text):
        depths.append(_to_millimeters(float(match.group(1).replace("．", ".")), match.group(2)))
    for match in _CHINESE.finditer(text):
        depths.append(_to_millimeters(_chinese_number(match.group(1)), match.group(2)))
    return [int(round(value)) for value in depths if value > 0 and float(value).is_integer()]
