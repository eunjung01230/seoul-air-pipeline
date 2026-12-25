import argparse
import sys
import time
from datetime import date, timedelta

from . import config, extract, store
from .job import run_day, today


def main() -> int:
    parser = argparse.ArgumentParser(prog="python -m pipeline", description="서울 시간별 대기질 파이프라인")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("check", help="인증키로 5건만 받아 본다 (DB 를 쓰지 않음)")
    commands.add_parser("daily", help="어제와 오늘을 받는다")
    for name, text in [("backfill", "과거를 채운다. 이미 끝난 날은 건너뛴다"),
                       ("rebuild", "API 를 부르지 않고 저장해 둔 원본으로 다시 만든다")]:
        command = commands.add_parser(name, help=text)
        command.add_argument("start", type=date.fromisoformat, help="YYYY-MM-DD")
        command.add_argument("end", type=date.fromisoformat, help="YYYY-MM-DD")
    args = parser.parse_args()

    if args.command == "check":
        day = today() - timedelta(days=1)
        try:
            total, rows = extract.fetch_page(config.API_BASE, config.api_key(), day, 1, 5)
        except (extract.ApiError, extract.ApiUnavailable) as error:
            print(f"실패: {error}")
            return 1
        print(f"{day} 전체 {total}건 중 {len(rows)}건을 받았습니다")
        return 0

    if args.command == "daily":
        days = [today() - timedelta(days=1), today()]
    else:
        if args.start > args.end or args.end > today():
            parser.error("시작일은 종료일보다 늦을 수 없고, 종료일은 오늘을 넘을 수 없습니다")
        days = [args.start + timedelta(days=n) for n in range((args.end - args.start).days + 1)]

    fetch = None
    if args.command != "rebuild":
        key = config.api_key()

        def fetch(day):
            return extract.fetch_day(config.API_BASE, key, day)

    connection = store.connect(config.db_params())
    try:
        store.create_tables(connection)
        if args.command == "backfill":
            done = store.finished_days(connection)
            skipped = [day for day in days if day in done]
            days = [day for day in days if day not in done]
            print(f"{len(skipped)}일은 이미 끝나 건너뜁니다")
        failed = 0
        for index, day in enumerate(days):
            if index and args.command == "backfill":
                time.sleep(0.5)  # 공공 서버에 한꺼번에 몰리지 않게 한다
            failed += not run_day(connection, day, fetch)
        print(f"성공 {len(days) - failed}일, 실패 {failed}일")
        return 1 if failed else 0
    finally:
        connection.close()


if __name__ == "__main__":
    sys.exit(main())
