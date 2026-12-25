"""실제 MySQL 로 확인한다. 이름이 _test 로 끝나는 DB 에서만 돈다."""
import os
from datetime import date, datetime

import pytest

from pipeline import config, job, store
from pipeline.extract import ApiUnavailable

DAY = date(2026, 12, 24)
STATIONS = [f"구{n:02}" for n in range(25)]


def day_rows(hours=24, pm25=20.0):
    return [{"MSRMT_DT": f"20261224{h:02}00", "MSRSTN_NM": s, "NTDX": 0.03, "OZON": 0.02,
             "CBMX": 0.5, "SPDX": 0.003, "PM": 40.0, "FPM": pm25} for h in range(hours) for s in STATIONS]


@pytest.fixture
def db():
    name = os.getenv("TEST_DB_NAME", "")
    if not name:
        pytest.skip("TEST_DB_NAME 이 없어 DB 시험을 건너뜁니다")
    assert name.endswith("_test"), "시험은 _test 로 끝나는 DB 에서만 돌립니다"
    connection = store.connect(config.db_params() | {"database": name})
    with connection.cursor() as cursor:
        cursor.execute("DROP VIEW IF EXISTS running_hour")
        cursor.execute("DROP TABLE IF EXISTS raw_air_day, air_hourly, pipeline_run")
    store.create_tables(connection)
    yield connection
    connection.close()


def query(connection, sql):
    with connection.cursor() as cursor:
        cursor.execute(sql)
        return cursor.fetchall()


def test_두_번_돌려도_줄이_늘지_않고_새_값으로_바뀐다(db):
    assert job.run_day(db, DAY, lambda _: day_rows(pm25=20.0))
    assert job.run_day(db, DAY, lambda _: day_rows(pm25=30.0))
    assert query(db, "SELECT COUNT(*), MIN(pm25), MAX(pm25) FROM air_hourly") == ((600, 30, 30),)
    assert query(db, "SELECT COUNT(*) FROM raw_air_day") == ((2,),)


def test_더_적게_받으면_있던_자료를_지킨다(db):
    assert job.run_day(db, DAY, lambda _: day_rows())
    assert not job.run_day(db, DAY, lambda _: day_rows(hours=3))
    assert query(db, "SELECT COUNT(*) FROM air_hourly") == ((600,),)
    assert query(db, "SELECT status FROM pipeline_run ORDER BY id") == (("ok",), ("failed",))


def test_싣다가_실패하면_이전_자료로_되돌린다(db):
    assert job.run_day(db, DAY, lambda _: day_rows())
    records = [{"measured_at": datetime(2026, 12, 24, 1), "station": f"새{n}", "pm10": 1, "pm25": 1,
                "o3": 1, "no2": 1, "co": 1, "so2": 1} for n in range(601)]
    records[-1]["station"] = None
    with pytest.raises(Exception):
        store.replace_day(db, DAY, records)
    assert query(db, "SELECT COUNT(*), MAX(pm25) FROM air_hourly") == ((600, 20),)


def test_API가_실패하면_기록만_남긴다(db):
    def broken(_):
        raise ApiUnavailable("3번 시도했지만 실패했습니다")
    assert not job.run_day(db, DAY, broken)
    assert query(db, "SELECT status, loaded_rows FROM pipeline_run") == (("failed", None),)
    assert query(db, "SELECT COUNT(*) FROM air_hourly") == ((0,),)


def test_빠진_줄을_세고_다시_받을_날로_남긴다(db):
    assert job.run_day(db, DAY, lambda _: day_rows(hours=23))
    assert query(db, "SELECT missing_rows FROM pipeline_run") == ((25,),)
    assert store.finished_days(db) == set()
    assert job.run_day(db, DAY, lambda _: day_rows())
    assert store.finished_days(db) == {DAY}


def test_원본만으로_다시_만든다(db):
    assert job.run_day(db, DAY, lambda _: day_rows())
    query(db, "DELETE FROM air_hourly")
    assert job.run_day(db, DAY, None)
    assert query(db, "SELECT COUNT(*) FROM air_hourly") == ((600,),)


def test_모르는_값은_비율에서_뺀다(db):
    rows = day_rows(hours=1, pm25=20.0)
    rows[0]["FPM"] = None
    rows[1]["FPM"] = 36
    assert job.run_day(db, DAY, lambda _: rows)
    result = dict((s, (n, ok)) for s, n, ok in query(db, "SELECT station, days_measured, ok_percent FROM running_hour"))
    assert result["구00"] == (0, None)
    assert result["구01"] == (1, 0)
    assert result["구02"] == (1, 100)
