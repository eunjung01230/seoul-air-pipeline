"""설정은 환경변수로만 받는다. 로컬에서는 .env 를 읽는다."""
import os

from dotenv import load_dotenv

load_dotenv()

API_BASE = os.getenv("SEOUL_API_BASE", "http://openapi.seoul.go.kr:8088")


def api_key() -> str:
    key = os.getenv("SEOUL_API_KEY", "")
    if not key:
        raise SystemExit("SEOUL_API_KEY 가 비어 있습니다. README 의 '인증키 받기'를 확인하세요.")
    return key


def db_params() -> dict:
    return {
        "host": os.getenv("DB_HOST", "127.0.0.1"),
        "port": int(os.getenv("DB_PORT", "3307")),
        "user": os.getenv("DB_USER", "air"),
        "password": os.getenv("DB_PASSWORD", ""),
        "database": os.getenv("DB_NAME", "air"),
    }
