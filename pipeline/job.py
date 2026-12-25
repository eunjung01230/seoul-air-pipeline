"""하루치 작업: 받기 → 원본 저장 → 변환·검사 → 싣기 → 기록."""
import time
from collections.abc import Callable
from datetime import date, datetime, timedelta, timezone

from . import store
from .extract import ApiError, ApiUnavailable
from .transform import FIELDS, QualityError, to_records

KST = timezone(timedelta(hours=9))
EXPECTED_ROWS = 25 * 24


def today() -> date:
    return datetime.now(KST).date()


def run_day(connection, day: date, fetch: Callable[[date], list[dict]] | None) -> bool:
    """fetch 가 None 이면 API 를 부르지 않고 저장해 둔 원본으로 다시 만든다."""
    started = time.monotonic()
    try:
        if fetch:
            rows = fetch(day)
            if not rows:
                raise QualityError("받은 자료가 없습니다")
            store.save_raw(connection, day, rows)
        else:
            rows = store.latest_raw(connection, day)
            if rows is None:
                raise QualityError("저장해 둔 원본이 없습니다")
        records = to_records(rows, day)
        store.replace_day(connection, day, records)
    except (ApiError, ApiUnavailable, QualityError) as error:
        seconds = time.monotonic() - started
        store.save_run(connection, day, "failed", seconds, error=str(error)[:300])
        print(f"{day} 실패: {error}")
        return False

    seconds = time.monotonic() - started
    missing = max(EXPECTED_ROWS - len(records), 0) if day < today() else None
    nulls = sum(record[name] is None for record in records for name in FIELDS.values())
    store.save_run(connection, day, "ok", seconds, loaded=len(records), missing=missing, nulls=nulls)
    print(f"{day} 완료: {len(records)}건, 빠진 줄 {'집계 전' if missing is None else missing}, 빈 값 {nulls}")
    return True
