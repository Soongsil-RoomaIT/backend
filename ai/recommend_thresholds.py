"""환경 기반 기준값 추천 (SAD 4.1 AI ②, D 담당).

최근 7일 실내 온습도로 제습기 켜기·끄기 습도의 추천값을 계산해 PostgreSQL recommendation 테이블에
PROPOSED로 저장합니다. 웹은 Cloud Server의 GET /api/recommendations로 이를 보여 주고, 사용자가
"적용"을 눌러야 기준값이 바뀝니다. 사용자의 수동 조작 이력은 쓰지 않습니다(v1.4).

계산 방법
1. 측정값을 1시간 평균으로 묶고, 온도·습도가 모두 있는 시간이 72시간(3일) 미만이면 추천하지 않음
2. 곰팡이 위험 습도 = 80 - (평균 실내 온도 - 15), 68~80 %로 제한
   (곰팡이 생장 최저 습도가 온도가 높을수록 낮아지는 경향을 1 °C당 1 %p로 단순화한 근사)
3. 제습기 켜기 = 곰팡이 위험 습도 - 5 (여유). 켜기 기준을 넘은 시간이 30 % 이상인 늘 습한 방이면 3 %p 더 낮춤
4. 켜기는 60~80 %로 제한, 끄기 = 켜기 - 10 (반복 켜고 끄기 방지)
5. 현재 값과 2 %p 미만 차이면 추천하지 않음. 같은 규칙의 처리 전 추천(PROPOSED)은 새 추천으로 교체

실행: python ai/recommend_thresholds.py [--dry-run]   (DATABASE_URL 필요, 하루 1회)
"""
import argparse
import datetime as dt
import json
import os
import statistics
import sys
import uuid

WINDOW_DAYS = 7
MIN_HOURS = 72
MIN_CHANGE = 2
# Cloud Server 규칙 ID -> 설정 키 (cloud-server src/automation.js)
RULES = (("humidityHigh", "humidityOn"), ("humidityLow", "humidityOff"))


def mold_humidity(temperature):
    return max(68.0, min(80.0, 80.0 - (temperature - 15.0)))


def recommend(hourly, settings):
    """hourly: [(평균 온도, 평균 습도)] 1시간 단위. 반환: (추천 목록, 근거 시간 수)."""
    rows = [(t, h) for t, h in hourly if t is not None and h is not None]
    if len(rows) < MIN_HOURS:
        return [], len(rows)
    mean_temp = statistics.fmean(t for t, _ in rows)
    risk = mold_humidity(mean_temp)
    on = risk - 5
    humid_share = sum(h > on for _, h in rows) / len(rows)
    if humid_share >= 0.3:
        on -= 3
    on = round(max(60.0, min(80.0, on)))
    values = {"humidityOn": on, "humidityOff": on - 10}
    reason = (f"최근 {WINDOW_DAYS}일 실내 평균 {mean_temp:.1f}°C, 곰팡이 위험 습도 약 {risk:.0f}%, "
              f"제습기 켜기 기준 초과 시간 {humid_share:.0%}")
    items = []
    for metric, key in RULES:
        current = settings.get(key)
        proposed = values[key]
        if isinstance(current, (int, float)) and abs(current - proposed) < MIN_CHANGE:
            continue
        items.append({"metric": metric, "current": current, "proposed": proposed,
                      "evidenceCount": len(rows), "reason": reason})
    return items, len(rows)


def load(cur, now):
    since = now - dt.timedelta(days=WINDOW_DAYS)
    cur.execute(
        "SELECT avg(temperature), avg(humidity) FROM sensor_readings "
        "WHERE measured_at >= %s AND measured_at < %s GROUP BY date_trunc('hour', measured_at)",
        (since, now))
    hourly = cur.fetchall()
    cur.execute("SELECT settings FROM automation WHERE id = 'room-1'")
    row = cur.fetchone()
    return hourly, (row[0] if row else {})


def save(cur, items, now):
    created = now.astimezone(dt.timezone.utc).isoformat().replace("+00:00", "Z")
    saved = []
    for item in items:
        cur.execute(
            "SELECT payload FROM recommendation WHERE payload->>'status' = 'PROPOSED' AND payload->>'metric' = %s",
            (item["metric"],))
        pending = [r[0] for r in cur.fetchall()]
        if any(p.get("proposed") == item["proposed"] and p.get("current") == item["current"] for p in pending):
            continue
        cur.execute(
            "DELETE FROM recommendation WHERE payload->>'status' = 'PROPOSED' AND payload->>'metric' = %s",
            (item["metric"],))
        record = {"id": "rec-" + uuid.uuid4().hex[:12], "status": "PROPOSED", "createdAt": created,
                  "appliedAt": None, **item}
        cur.execute("INSERT INTO recommendation (id, payload) VALUES (%s, %s::jsonb)",
                    (record["id"], json.dumps(record, ensure_ascii=False)))
        saved.append(record)
    return saved


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dry-run", action="store_true", help="계산만 하고 저장하지 않음")
    args = parser.parse_args(argv)
    url = os.environ.get("DATABASE_URL")
    if not url:
        sys.exit("DATABASE_URL이 필요합니다.")
    import psycopg  # 계산 함수 테스트는 DB 드라이버 없이 실행되도록 여기서 가져옴

    now = dt.datetime.now(dt.timezone.utc)
    with psycopg.connect(url) as conn, conn.cursor() as cur:
        hourly, settings = load(cur, now)
        items, hours = recommend(hourly, settings)
        if hours < MIN_HOURS:
            print(f"데이터 부족: 온습도가 있는 시간 {hours}/{MIN_HOURS}. 추천하지 않습니다.")
            return 0
        if args.dry_run:
            print(json.dumps(items, ensure_ascii=False, indent=2))
            conn.rollback()
            return 0
        saved = save(cur, items, now)
    print(f"근거 {hours}시간, 새 추천 {len(saved)}건: " +
          (", ".join(f"{r['metric']} {r['current']}→{r['proposed']}" for r in saved) or "변경 없음"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
