"""서울 실시간 도시데이터(인구·상권) 수집기.

한 번 실행하면 대상 장소를 한 바퀴 호출해 SQLite에 적재하고 끝난다.
Windows 작업 스케줄러가 5분마다 실행한다.
- 실시간 인구(citydata_ppltn): 5분 갱신 → 매 실행마다 호출
- 실시간 상권(citydata_cmrcl): 10분 갱신 → 짝수 5분 슬롯에서만 호출
같은 장소·같은 데이터 시각은 한 번만 저장한다(UNIQUE).

사용법: python collect.py [--force-cmrcl]
"""
import datetime as dt
import json
import sqlite3
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PROJECT = ROOT.parent
DB = ROOT / "data" / "citydata.sqlite"
LOG = ROOT / "data" / "collect.log"

# (장소명, 역할, 상권 데이터 여부)  역할: festa=축제장 측, alley=골목 측
PLACES = [
    ("광화문광장", "festa", False),
    ("광화문·덕수궁", "festa", True),
    ("보신각", "festa", True),
    ("DDP(동대문디자인플라자)", "festa", True),
    ("종로·청계 관광특구", "festa", True),
    ("뚝섬한강공원", "festa", False),
    ("익선동", "alley", True),
    ("인사동", "alley", True),
    ("서촌", "alley", True),
    ("북촌한옥마을", "alley", True),
    ("북창동 먹자골목", "alley", True),
    ("덕수궁길·정동길", "alley", True),
    ("남대문시장", "alley", True),
    ("광장(전통)시장", "alley", True),
    ("명동 관광특구", "alley", True),
    ("동대문 관광특구", "alley", True),
    ("성수카페거리", "alley", True),
]

SCHEMA = """
CREATE TABLE IF NOT EXISTS raw (
    svc        TEXT NOT NULL,   -- ppltn | cmrcl
    area_nm    TEXT NOT NULL,
    area_cd    TEXT,
    role       TEXT,
    data_time  TEXT NOT NULL,   -- 데이터 기준 시각 (API 제공값)
    fetched_at TEXT NOT NULL,   -- 수집 시각 (로컬)
    level      TEXT,            -- 혼잡도 / 상권 현황 단계
    val_min    REAL,            -- 추정인구 최소 / 결제금액 최소
    val_max    REAL,            -- 추정인구 최대 / 결제금액 최대
    cnt        REAL,            -- 상권: 결제 건수
    json       TEXT NOT NULL,
    UNIQUE (svc, area_nm, data_time)
);
CREATE TABLE IF NOT EXISTS errors (
    fetched_at TEXT, svc TEXT, area_nm TEXT, message TEXT
);
"""


def load_key() -> str:
    for line in (PROJECT / ".env").read_text(encoding="utf-8").splitlines():
        if line.startswith("open_api_key="):
            return line.split("=", 1)[1].strip().strip('"')
    raise SystemExit("open_api_key not found in .env")


def call(key: str, svc: str, name: str) -> dict:
    url = f"http://openapi.seoul.go.kr:8088/{key}/json/citydata_{svc}/1/5/{urllib.parse.quote(name)}"
    with urllib.request.urlopen(url, timeout=30) as r:
        return json.loads(r.read().decode("utf-8"))


def parse(svc: str, d: dict):
    """(area_cd, data_time, level, min, max, cnt, payload) 또는 None"""
    if svc == "ppltn":
        rows = d.get("SeoulRtd.citydata_ppltn")
        if not rows:
            return None
        r = rows[0]
        return (r.get("AREA_CD"), r.get("PPLTN_TIME"), r.get("AREA_CONGEST_LVL"),
                _f(r.get("AREA_PPLTN_MIN")), _f(r.get("AREA_PPLTN_MAX")), None, r)
    c = d.get("LIVE_CMRCL_STTS")
    if not c:
        return None
    return (d.get("AREA_CD"), c.get("CMRCL_TIME"), c.get("AREA_CMRCL_LVL"),
            _f(c.get("AREA_SH_PAYMENT_AMT_MIN")), _f(c.get("AREA_SH_PAYMENT_AMT_MAX")),
            _f(c.get("AREA_SH_PAYMENT_CNT")), c)


def _f(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def main():
    DB.parent.mkdir(parents=True, exist_ok=True)
    key = load_key()
    now = dt.datetime.now()
    fetched_at = now.strftime("%Y-%m-%d %H:%M:%S")
    do_cmrcl = "--force-cmrcl" in sys.argv or (now.minute // 5) % 2 == 0

    con = sqlite3.connect(DB)
    con.executescript(SCHEMA)
    new = err = 0
    for name, role, has_cmrcl in PLACES:
        svcs = ["ppltn"] + (["cmrcl"] if has_cmrcl and do_cmrcl else [])
        for svc in svcs:
            try:
                d = call(key, svc, name)
                p = parse(svc, d)
                if p is None:
                    raise ValueError(json.dumps(d, ensure_ascii=False)[:300])
                area_cd, data_time, level, vmin, vmax, cnt, payload = p
                cur = con.execute(
                    "INSERT OR IGNORE INTO raw VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                    (svc, name, area_cd, role, data_time, fetched_at, level, vmin, vmax, cnt,
                     json.dumps(payload, ensure_ascii=False)))
                new += cur.rowcount
            except Exception as e:  # 한 장소 실패가 전체를 멈추지 않게
                err += 1
                con.execute("INSERT INTO errors VALUES (?,?,?,?)", (fetched_at, svc, name, str(e)[:500]))
            time.sleep(0.2)
    con.commit()
    con.close()
    exported = ""
    if now.minute < 5:  # 매시 첫 실행 때 공유용 CSV 갱신
        try:
            sys.path.insert(0, str(ROOT))  # -I 실행 시 스크립트 폴더가 경로에 없음
            import export
            exported = f" exported={export.main()}"
        except Exception as e:
            exported = f" export_err={e}"
    with LOG.open("a", encoding="utf-8") as f:
        f.write(f"{fetched_at} cmrcl={int(do_cmrcl)} new={new} err={err}{exported}\n")


if __name__ == "__main__":
    main()
