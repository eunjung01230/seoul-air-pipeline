"""서울 열린데이터광장에서 하루치 시간별 대기질을 받는다.

- 오류도 HTTP 200 으로 오고, 형식이 XML 일 때가 있다. 그래서 상태 코드가 아니라 본문의 코드를 본다.
- 요청 주소에 인증키가 들어 있어, 주소와 원래 예외 메시지를 로그나 오류에 남기지 않는다.
"""
import json
import re
import time
import urllib.error
import urllib.request
from datetime import date

SERVICE = "TimeAverageAirQuality"
PAGE_SIZE = 1000
TIMEOUT_SECONDS = 15
RETRY_WAITS = (1, 3)  # 처음 실패한 뒤 1초, 3초 쉬고 다시 부른다


class ApiError(Exception):
    """API 가 거절했거나 모르는 모양으로 응답했다. 다시 불러도 같으므로 재시도하지 않는다."""


class ApiUnavailable(Exception):
    """시간 초과, 연결 실패, 5xx. 재시도를 다 써도 실패했다."""


def fetch_day(base: str, key: str, day: date) -> list[dict]:
    """하루치 원본 행. 자료가 없으면 빈 목록."""
    rows: list[dict] = []
    while True:
        start = len(rows) + 1
        total, page = fetch_page(base, key, day, start, start + PAGE_SIZE - 1)
        rows += page
        if len(rows) == total:
            return rows
        if not page or len(rows) > total:
            raise ApiError(f"{day}: 전체 {total}건이라고 했지만 {len(rows)}건을 받았습니다")


def fetch_page(base: str, key: str, day: date, start: int, end: int) -> tuple[int, list[dict]]:
    url = f"{base}/{key}/json/{SERVICE}/{start}/{end}/{day:%Y%m%d}"
    return parse(_get(url))


def parse(body: bytes) -> tuple[int, list[dict]]:
    text = body.decode("utf-8", "replace")
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        code = re.search(r"<CODE>([A-Z]+-\d+)</CODE>", text)
        raise ApiError(f"API 오류 {code[1] if code else '(알 수 없는 응답)'}") from None

    payload = data.get(SERVICE, data) if isinstance(data, dict) else {}
    code = (payload.get("RESULT") or {}).get("CODE")
    if code == "INFO-200":  # 해당하는 데이터가 없음
        return 0, []
    if code != "INFO-000":
        raise ApiError(f"API 오류 {code or '(알 수 없는 응답)'}")
    try:
        return int(payload["list_total_count"]), list(payload["row"])
    except (KeyError, TypeError, ValueError):
        raise ApiError("응답에 list_total_count 나 row 가 없습니다") from None


def _get(url: str) -> bytes:
    for wait in (*RETRY_WAITS, None):
        try:
            with urllib.request.urlopen(url, timeout=TIMEOUT_SECONDS) as response:
                return response.read()
        except urllib.error.HTTPError as error:
            if error.code < 500:
                raise ApiError(f"HTTP {error.code}") from None
            reason = f"HTTP {error.code}"
        except OSError as error:  # URLError, 시간 초과, 연결 끊김
            reason = type(error).__name__
        if wait is None:
            raise ApiUnavailable(f"{len(RETRY_WAITS) + 1}번 시도했지만 실패했습니다 ({reason})")
        time.sleep(wait)
    raise AssertionError("도달하지 않는다")
