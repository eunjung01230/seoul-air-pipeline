from datetime import date, datetime

import pytest

from pipeline.transform import QualityError, to_records

DAY = date(2026, 12, 24)


def row(**changes):
    return {"MSRMT_DT": "202612242300", "MSRSTN_NM": "송파구", "NTDX": 0.0364, "OZON": 0.0165,
            "CBMX": 0.78, "SPDX": 0.0029, "PM": 81.0, "FPM": 67.0} | changes


def test_이름과_시각을_바꾼다():
    [record] = to_records([row()], DAY)
    assert record["measured_at"] == datetime(2026, 12, 24, 23)
    assert (record["station"], record["pm10"], record["pm25"]) == ("송파구", 81.0, 67.0)


@pytest.mark.parametrize("value", [None, "", "-", -1])
def test_빈_값과_음수는_0이_아니라_모름이다(value):
    assert to_records([row(FPM=value)], DAY)[0]["pm25"] is None


def test_0은_측정값으로_둔다():
    assert to_records([row(FPM=0)], DAY)[0]["pm25"] == 0


@pytest.mark.parametrize("rows", [
    [row(), row()],                        # 중복
    [row(MSRMT_DT="202612252300")],        # 다른 날짜
    [row(MSRMT_DT="2026-12-24")],          # 모르는 시각 형식
    [row(FPM="많음")],                     # 숫자가 아님
    [row(FPM=float("nan"))],
    [row(MSRSTN_NM=" ")],                  # 측정소 없음
    [{k: v for k, v in row().items() if k != "FPM"}],  # 칸이 사라짐
])
def test_믿을_수_없는_하루는_싣지_않는다(rows):
    with pytest.raises(QualityError):
        to_records(rows, DAY)
