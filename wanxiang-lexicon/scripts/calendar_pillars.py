"""万象辞的节气四柱，使用出生地民用钟时、午夜换日。"""

from bisect import bisect_right
from datetime import date, datetime, time, timedelta, timezone
from functools import lru_cache
from pathlib import Path
import re
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


STEMS = "甲乙丙丁戊己庚辛壬癸"
BRANCHES = "子丑寅卯辰巳午未申酉戌亥"
JIE = "小寒 立春 惊蛰 清明 立夏 芒种 小暑 立秋 白露 寒露 立冬 大雪".split()
EDGE_MARGIN = timedelta(minutes=2)
UTC = timezone.utc


@lru_cache(maxsize=1)
def _solar_terms():
    path = Path(__file__).resolve().parents[1] / "references" / "jie-utc.txt"
    instants = []
    pairs = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line or line.startswith("#"):
            continue
        year_text, *cells = line.split()
        year = int(year_text)
        if len(cells) != 12:
            raise ValueError("交节表有一行缺少月份。")
        for month, cell in enumerate(cells, 1):
            point = datetime(year, month, int(cell[:2]), int(cell[2:4]), int(cell[4:]), tzinfo=UTC)
            solar_year = year - (month == 1)
            year_index = (solar_year - 1984) % 60
            month_index = (month - 2) % 12
            month_stem = ((year_index % 5 + 1) * 2 + month_index) % 10
            year_pillar = STEMS[year_index % 10] + BRANCHES[year_index % 12]
            month_pillar = STEMS[month_stem] + BRANCHES[(month_index + 2) % 12]
            instants.append(point)
            pairs.append((year_pillar, month_pillar))
    return instants, pairs


def _zone(text):
    if text in {"UTC", "Z", "GMT"}:
        return UTC
    offset = re.fullmatch(r"(?:UTC|GMT)?([+-])(\d{1,2}):?(\d{2})", text, re.IGNORECASE)
    if offset:
        sign, hours, minutes = offset.groups()
        h, m = int(hours), int(minutes)
        if m >= 60 or h > 14 or (h == 14 and m != 0):
            raise ValueError("请给出实际出生地时区或有效偏移，如 Asia/Shanghai 或 +08:00。")
        delta = timedelta(hours=h, minutes=m)
        return timezone(delta if sign == "+" else -delta)
    try:
        return ZoneInfo(text)
    except (ZoneInfoNotFoundError, ValueError):
        raise ValueError("无法识别出生地时区，请给出 IANA 名称或出生时实际 UTC 偏移。") from None


def _instants(wall, zone):
    possible = set()
    for fold in (0, 1):
        moment = wall.replace(tzinfo=zone, fold=fold).astimezone(UTC)
        if moment.astimezone(zone).replace(tzinfo=None) == wall:
            possible.add(moment)
    return sorted(possible)


def _date_edges(day, zone):
    start = datetime.combine(day, time.min)
    end = datetime.combine(day, time.max)
    early, late = _instants(start, zone), _instants(end, zone)
    if early and late:
        return min(early), max(late)
    # Handle a local midnight skipped by a clock change or an entire deleted date.
    options = []
    for minute in range(1440):
        options.extend(_instants(start + timedelta(minutes=minute), zone))
    if not options:
        raise ValueError("出生地当时的时区规则跳过了这一公历日期，请核对记录。")
    return min(options), max(options) + timedelta(minutes=1, microseconds=-1)


def calculate_pillars(birthday: date, time_text=None, zone_text=None):
    """返回年、月、日、时；交节不确定时保留候选，不假设时刻或地点。"""
    if not isinstance(birthday, date) or not 1901 <= birthday.year <= 2100:
        raise ValueError("交节表支持 1901—2100 年的公历日期。")
    clock = None
    if time_text:
        if not re.fullmatch(r"\d{1,2}:\d{2}(:\d{2})?", time_text.strip()):
            raise ValueError("请按当地24小时制 HH:MM 填写出生钟时。")
        try:
            clock = time(*(int(item) for item in time_text.strip().split(":")))
        except ValueError:
            raise ValueError("请填写有效的出生钟时。") from None
    zone = _zone(zone_text.strip()) if zone_text else None
    notes = []
    if clock is not None and zone is not None:
        wall = datetime.combine(birthday, clock)
        options = _instants(wall, zone)
        if not options:
            raise ValueError("当地夏令时或时制变更跳过了这一钟点，请核对出生记录。")
        if len(options) > 1:
            notes.append("出生钟点位于回拨重叠时段；若需区分交节先后，请给出当时的 UTC 偏移。")
        windows = [(moment, moment) for moment in options]
    elif zone is not None:
        windows = [_date_edges(birthday, zone)]
    else:
        start = datetime.combine(birthday, clock or time.min, tzinfo=UTC)
        end = datetime.combine(birthday, clock or time.max, tzinfo=UTC)
        # Without the place, envelope all terrestrial civil clock offsets conservatively.
        windows = [(start - timedelta(hours=15), end + timedelta(hours=15))]
    instants, pairs = _solar_terms()
    indices = set()
    cutoffs = set()
    for start, end in windows:
        first = bisect_right(instants, start - EDGE_MARGIN) - 1
        last = bisect_right(instants, end + EDGE_MARGIN) - 1
        if first < 0:
            raise ValueError("出生日期超出交节表范围。")
        indices.update(range(first, last + 1))
        cutoffs.update(range(first + 1, last + 1))
    candidates = list(dict.fromkeys(pairs[i] for i in sorted(indices)))
    if len(candidates) > 1:
        # A fold can put the two possible instants on opposite sides of a term.
        if not cutoffs:
            cutoffs.update(range(min(indices) + 1, max(indices) + 1))
        for i in sorted(cutoffs):
            switch = instants[i]
            notes.append(f"{JIE[switch.month-1]}约在 {switch:%Y-%m-%d %H:%M} UTC；交节时段保留前后两组可能。")
    years = {p[0] for p in candidates}
    months = {p[1] for p in candidates}
    day_index = (birthday - date(1949, 10, 1)).days % 60
    day_pillar = STEMS[day_index % 10] + BRANCHES[day_index % 12]
    hour_pillar = None
    if clock is not None:
        hour_branch = ((clock.hour + 1) // 2) % 12
        hour_pillar = STEMS[((day_index % 5) * 2 + hour_branch) % 10] + BRANCHES[hour_branch]
    result = {"年柱": next(iter(years)) if len(years) == 1 else None,
              "月柱": next(iter(months)) if len(months) == 1 else None,
              "日柱": day_pillar, "时柱": hour_pillar}
    if len(candidates) > 1:
        result["年月候选"] = [{"年柱": y, "月柱": m} for y, m in candidates]
    if notes:
        result["交节说明"] = notes
    return result
