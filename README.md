# seoul-air-pipeline

서울 25개 구의 시간별 대기질을 매일 받아 MySQL에 쌓는 데이터 파이프라인입니다. 쌓은 자료로 "우리 구에서는 몇 시에 달리면 공기가 좋은가"에 답합니다.

자료: 서울 열린데이터광장 [시간별 평균 대기오염도](https://data.seoul.go.kr/dataList/OA-2221/S/1/datasetView.do) (하루 600건 = 25개 구 × 24시간)

## 흐름

```mermaid
flowchart LR
    A[서울시 API] -->|재시도, 건수 확인| B[(raw_air_day<br/>원본)]
    B --> C{품질 검사}
    C -->|통과| D[(air_hourly<br/>정제)]
    C -->|실패| E[(pipeline_run<br/>실행 기록)]
    D --> E
    D --> F[running_hour<br/>구·시간대별 요약]
```

## 정한 것과 이유

| 상황 | 동작 | 이유 |
|---|---|---|
| 같은 날을 다시 실행 | 하루치를 한 트랜잭션에서 통째로 바꿈 | 몇 번을 돌려도 결과가 같다 |
| 전보다 적은 자료가 옴 | 바꾸지 않고 실패로 기록 | 일부만 온 응답이 멀쩡한 자료를 지우지 않게 한다 |
| 오류가 HTTP 200으로 옴 | 본문의 결과 코드로 판단 | 이 API는 인증 오류도 200과 XML로 보낸다 |
| 값이 비어 있음 | 0이 아니라 NULL | '모름'과 '깨끗함'은 다르다 |
| 변환 규칙이 바뀜 | 저장한 원본으로 다시 만듦 | API를 다시 부르지 않는다 |
| 과거를 채우다 중단 | 끝난 날은 건너뛰고 이어서 | 처음부터 다시 받지 않는다 |

## 실행

Python 3.12와 Docker가 필요합니다.

### 1. 인증키 받기

[서울 열린데이터광장](https://data.seoul.go.kr)에 로그인하고 인증키를 신청합니다. `.env.example`을 `.env`로 복사해 `SEOUL_API_KEY`에 받은 키를, `DB_PASSWORD`에 새로 정한 비밀번호를 넣습니다.

### 2. 준비

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
docker compose up -d --wait
python -m pipeline check
```

### 3. 수집

```powershell
python -m pipeline backfill 2026-10-01 2026-12-25   # 과거 채우기
python -m pipeline daily                            # 어제와 오늘
python -m pipeline rebuild 2026-10-01 2026-12-25    # 저장한 원본으로 다시 만들기
```

하나라도 실패하면 종료 코드가 1입니다.

## 시험

DB 시험은 실제 MySQL에서 돌고, `TEST_DB_NAME`이 없으면 건너뜁니다. CI에서는 모두 실행합니다. 시험은 실제 API를 부르지 않습니다.

```powershell
python -m pytest
```

## 한계

- API가 HTTPS를 지원하지 않아 인증키가 암호화되지 않은 채 전송됩니다. 이 키는 다른 곳에 쓰지 않습니다. 로그와 오류 메시지에는 키가 든 주소를 남기지 않습니다.
- 매일 자동으로 실행하는 설정은 아직 없습니다. `daily`를 직접 실행합니다.
- `running_hour`의 '좋음·보통' 기준은 초미세먼지 35㎍/㎥ 이하입니다. 운동해도 되는지에 대한 의학적 판단이 아닙니다.
