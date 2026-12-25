"""원본 행을 표에 넣을 모양으로 바꾸고 품질을 검사한다."""
from collections import Counter
from datetime import date, datetime

# 원본 이름 → 우리 이름. PM 은 미세먼지(PM10), FPM 은 초미세먼지(PM2.5)다.
FIELDS = {"PM": "pm10", "FPM": "pm25", "OZON": "o3", "NTDX": "no2", "CBMX": "co", "SPDX": "so2"}


class QualityError(Exception):
    """이 하루치는 싣지 않는다."""


def to_records(rows: list[dict], day: date) -> list[dict]:
    try:
        records = [_to_record(row) for row in rows]
    except (KeyError, TypeError, ValueError) as error:
        raise QualityError(f"읽을 수 없는 값이 있습니다 ({type(error).__name__}: {error})") from None

    keys = Counter((r["measured_at"], r["station"]) for r in records)
    duplicated = [k for k, n in keys.items() if n > 1]
    if duplicated:
        raise QualityError(f"같은 시각·측정소가 겹칩니다: {len(duplicated)}개")
    other_day = [r for r in records if r["measured_at"].date() != day]
    if other_day:
        raise QualityError(f"{day} 가 아닌 날짜가 섞였습니다: {len(other_day)}건")
    return records


def _to_record(row: dict) -> dict:
    station = str(row["MSRSTN_NM"]).strip()
    if not station:
        raise ValueError("측정소 이름이 비어 있음")
    record = {
        "measured_at": datetime.strptime(str(row["MSRMT_DT"]), "%Y%m%d%H%M"),
        "station": station,
    }
    for source, name in FIELDS.items():
        record[name] = _number(row[source])
    return record


def _number(value) -> float | None:
    """빈 값은 0 이 아니라 '모름'(NULL)이다. 음수는 측정값일 수 없으므로 모름으로 둔다."""
    if value is None or str(value).strip() in ("", "-"):
        return None
    number = float(value)
    if number != number or number in (float("inf"), float("-inf")):
        raise ValueError("숫자가 아닌 측정값")
    return number if number >= 0 else None
