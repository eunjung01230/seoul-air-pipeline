import json
import threading
from datetime import date
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from pipeline import extract

DAY = date(2026, 12, 24)
XML_ERROR = "<RESULT><CODE>INFO-100</CODE><MESSAGE><![CDATA[인증키가 유효하지 않습니다.]]></MESSAGE></RESULT>"


def page(total, rows):
    return json.dumps({extract.SERVICE: {
        "list_total_count": total, "RESULT": {"CODE": "INFO-000"}, "row": rows}})


@pytest.fixture
def server(monkeypatch):
    monkeypatch.setattr(extract, "RETRY_WAITS", (0, 0))
    replies, paths = [], []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            paths.append(self.path)
            status, body = replies.pop(0)
            self.send_response(status)
            self.end_headers()
            self.wfile.write(body.encode())

        def log_message(self, *_):
            pass

    http = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=http.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{http.server_port}", replies, paths
    http.shutdown()
    http.server_close()


def test_여러_쪽을_끝까지_받는다(server, monkeypatch):
    base, replies, paths = server
    monkeypatch.setattr(extract, "PAGE_SIZE", 2)
    replies += [(200, page(3, [{"n": 1}, {"n": 2}])), (200, page(3, [{"n": 3}]))]
    assert [r["n"] for r in extract.fetch_day(base, "KEY", DAY)] == [1, 2, 3]
    assert [p.split("/")[4:6] for p in paths] == [["1", "2"], ["3", "4"]]


def test_전체_건수보다_적게_오면_실패한다(server):
    base, replies, _ = server
    replies += [(200, page(3, [{"n": 1}])), (200, page(3, []))]
    with pytest.raises(extract.ApiError):
        extract.fetch_day(base, "KEY", DAY)


def test_자료가_없으면_빈_목록이다(server):
    base, replies, _ = server
    replies.append((200, '{"RESULT":{"CODE":"INFO-200","MESSAGE":"해당하는 데이터가 없습니다."}}'))
    assert extract.fetch_day(base, "KEY", DAY) == []


def test_200으로_온_XML_오류를_실패로_본다(server):
    base, replies, paths = server
    replies.append((200, XML_ERROR))
    with pytest.raises(extract.ApiError, match="INFO-100"):
        extract.fetch_day(base, "KEY", DAY)
    assert len(paths) == 1  # 다시 불러도 같은 오류는 재시도하지 않는다


def test_잠깐의_5xx는_다시_부른다(server):
    base, replies, paths = server
    replies += [(503, ""), (200, page(1, [{"n": 1}]))]
    assert len(extract.fetch_day(base, "KEY", DAY)) == 1
    assert len(paths) == 2


def test_계속_실패하면_멈추고_키를_남기지_않는다(server):
    base, replies, paths = server
    replies += [(503, "")] * 3
    with pytest.raises(extract.ApiUnavailable) as caught:
        extract.fetch_day(base, "SECRET-KEY", DAY)
    assert len(paths) == 3
    assert "SECRET-KEY" not in str(caught.value)


@pytest.mark.parametrize("body", ["", "[]", "{}", '{"TimeAverageAirQuality":{"RESULT":{"CODE":"INFO-000"}}}'])
def test_모르는_모양은_0건이_아니라_실패다(body):
    with pytest.raises(extract.ApiError):
        extract.parse(body.encode())
