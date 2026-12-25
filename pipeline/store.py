"""MySQL 에 싣는다. 하루치를 한 트랜잭션에서 통째로 바꿔, 몇 번을 다시 돌려도 결과가 같다."""
import json
from datetime import date, datetime, time, timedelta
from pathlib import Path

import pymysql

from .transform import FIELDS, QualityError

COLUMNS = ["measured_at", "station", *FIELDS.values()]


def connect(params: dict) -> pymysql.Connection:
    connection = pymysql.connect(**params, charset="utf8mb4", autocommit=True)
    with connection.cursor() as cursor:
        cursor.execute("SET time_zone = '+09:00'")
    return connection


def create_tables(connection) -> None:
    sql = Path(__file__).with_name("schema.sql").read_text(encoding="utf-8")
    sql = "\n".join(line for line in sql.splitlines() if not line.startswith("--"))
    with connection.cursor() as cursor:
        for statement in filter(str.strip, sql.split(";")):
            cursor.execute(statement)


def save_raw(connection, day: date, rows: list[dict]) -> None:
    with connection.cursor() as cursor:
        cursor.execute(
            "INSERT INTO raw_air_day (target_date, row_count, payload) VALUES (%s, %s, %s)",
            (day, len(rows), json.dumps(rows, ensure_ascii=False)),
        )


def latest_raw(connection, day: date) -> list[dict] | None:
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT payload FROM raw_air_day WHERE target_date = %s ORDER BY id DESC LIMIT 1", (day,)
        )
        found = cursor.fetchone()
    return json.loads(found[0]) if found else None


def replace_day(connection, day: date, records: list[dict]) -> None:
    start = datetime.combine(day, time())
    period = (start, start + timedelta(days=1))
    connection.begin()
    try:
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT COUNT(*) FROM air_hourly WHERE measured_at >= %s AND measured_at < %s FOR UPDATE",
                period,
            )
            before = cursor.fetchone()[0]
            if len(records) < before:
                raise QualityError(f"이미 {before}건이 있는데 {len(records)}건만 받아 바꾸지 않았습니다")
            cursor.execute(
                "DELETE FROM air_hourly WHERE measured_at >= %s AND measured_at < %s", period
            )
            cursor.executemany(
                f"INSERT INTO air_hourly ({', '.join(COLUMNS)}) "
                f"VALUES ({', '.join(['%s'] * len(COLUMNS))})",
                [[record[c] for c in COLUMNS] for record in records],
            )
        connection.commit()
    except BaseException:
        connection.rollback()
        raise


def save_run(connection, day: date, status: str, seconds: float, **result) -> None:
    with connection.cursor() as cursor:
        cursor.execute(
            "INSERT INTO pipeline_run (target_date, status, loaded_rows, missing_rows, null_values, error, seconds)"
            " VALUES (%s, %s, %s, %s, %s, %s, %s)",
            (day, status, result.get("loaded"), result.get("missing"), result.get("nulls"),
             result.get("error"), round(seconds, 2)),
        )


def finished_days(connection) -> set[date]:
    """마지막 실행이 성공했고 빠진 줄이 없는 날. 과거 채우기에서 건너뛴다."""
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT target_date FROM pipeline_run WHERE id IN"
            " (SELECT MAX(id) FROM pipeline_run GROUP BY target_date)"
            " AND status = 'ok' AND missing_rows = 0"
        )
        return {row[0] for row in cursor.fetchall()}
