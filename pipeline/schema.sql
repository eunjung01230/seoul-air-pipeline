-- 원본. 받은 그대로 쌓아 두면 변환 규칙이 바뀌어도 API 를 다시 부르지 않는다.
CREATE TABLE IF NOT EXISTS raw_air_day (
    id          BIGINT AUTO_INCREMENT PRIMARY KEY,
    target_date DATE     NOT NULL,
    row_count   INT      NOT NULL,
    payload     JSON     NOT NULL,
    fetched_at  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    KEY ix_raw_date (target_date, id)
);

-- 정제. 한 줄 = 한 시각의 한 측정소. NULL 은 '모름'이다.
CREATE TABLE IF NOT EXISTS air_hourly (
    measured_at DATETIME      NOT NULL,
    station     VARCHAR(30)   NOT NULL,
    pm10        DECIMAL(7, 2) NULL,
    pm25        DECIMAL(7, 2) NULL,
    o3          DECIMAL(7, 4) NULL,
    no2         DECIMAL(7, 4) NULL,
    co          DECIMAL(7, 3) NULL,
    so2         DECIMAL(7, 4) NULL,
    PRIMARY KEY (measured_at, station)
);

-- 실행 기록. missing_rows 는 25개 구 x 24시간에서 모자란 줄 수다. 아직 끝나지 않은 날은 NULL.
CREATE TABLE IF NOT EXISTS pipeline_run (
    id           BIGINT AUTO_INCREMENT PRIMARY KEY,
    target_date  DATE         NOT NULL,
    status       VARCHAR(10)  NOT NULL,
    loaded_rows  INT          NULL,
    missing_rows INT          NULL,
    null_values  INT          NULL,
    error        VARCHAR(300) NULL,
    seconds      DECIMAL(8, 2) NOT NULL,
    finished_at  DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    KEY ix_run_date (target_date, id)
);

-- 활용. 최근 30일 동안 구·시간대별로 초미세먼지가 '좋음'이나 '보통'(35 이하)이던 비율.
-- 30일이면 약 18,000줄이라 따로 저장하지 않고 볼 때 계산한다.
CREATE OR REPLACE VIEW running_hour AS
SELECT station,
       HOUR(measured_at)            AS hour_of_day,
       COUNT(pm25)                  AS days_measured,
       ROUND(AVG(pm25), 1)          AS avg_pm25,
       ROUND(AVG(pm25 <= 35) * 100) AS ok_percent
FROM air_hourly
WHERE measured_at >= (SELECT MAX(measured_at) FROM air_hourly) - INTERVAL 30 DAY
GROUP BY station, HOUR(measured_at);
