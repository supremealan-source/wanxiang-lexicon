"""按出生地的公历日期领取万象辞当日的雅词。仅使用 Python 标准库。"""

import argparse
import csv
import json
from datetime import date
from pathlib import Path

from calendar_pillars import calculate_pillars


def parse_date(text):
    try:
        value = date.fromisoformat(text)
    except ValueError:
        raise argparse.ArgumentTypeError("请填写有效的公历日期 YYYY-MM-DD。") from None
    if text != value.isoformat():
        raise argparse.ArgumentTypeError("请按 YYYY-MM-DD 填写日期。")
    return value


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("birthday", type=parse_date, help="出生地的公历日期")
    parser.add_argument("--today", type=parse_date, default=date.today(), help="用户当地今天的日期")
    parser.add_argument("--time", help="本次输入的当地出生钟时，例如 12:30")
    parser.add_argument("--zone", help="出生城市的 IANA 时区或明确的 UTC 偏移，例如 Asia/Shanghai")
    args = parser.parse_args()
    if not date(1901, 1, 1) <= args.birthday <= args.today:
        parser.error("日期应在 1901-01-01 与当地今天之间。也可直接指定一个雅词。")
    try:
        pillars = calculate_pillars(args.birthday, args.time, args.zone)
    except ValueError as error:
        parser.error(str(error))
    index = (args.birthday - date(1949, 10, 1)).days % 60
    cards_path = Path(__file__).resolve().parents[1] / "references" / "cards.tsv"
    with cards_path.open(encoding="utf-8", newline="") as cards:
        for card in csv.DictReader(cards, delimiter="\t"):
            for position in ("一", "二"):
                if int(card["日序" + position]) == index:
                    entry = {"日序": index, **pillars, **card}
                    print(json.dumps(entry, ensure_ascii=False))
                    return
    raise SystemExit("雅词表缺少所需日序。")


if __name__ == "__main__":
    main()
