"""수집 DB(citydata.sqlite)를 팀 공유용 일자별 CSV로 내보낸다.

export/YYYY-MM-DD/ 아래에 세 파일을 만든다 (데이터 기준 시각의 날짜 기준).
- ppltn.csv      실시간 인구: 혼잡도, 추정인구 범위, 성·연령·거주 비율
- cmrcl.csv      실시간 상권: 상권 단계, 결제 건수, 결제금액 범위, 성·연령 비율
- cmrcl_food.csv 실시간 상권 중 '음식·음료' 업종 중분류별 단계·건수·금액·가맹점 수

내용이 바뀐 파일만 다시 쓰므로 지난 날짜 파일은 git에서 변경으로 잡히지 않는다.
collect.py가 매시 첫 실행 때 호출한다. 직접 실행도 가능: python export.py
"""
import csv
import io
import json
import sqlite3
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DB = ROOT / "data" / "citydata.sqlite"
OUT = ROOT / "export"

PPLTN_COLS = ["data_time", "area_nm", "area_cd", "role", "congest_lvl", "ppltn_min", "ppltn_max",
              "male_rate", "female_rate", "rate_0", "rate_10", "rate_20", "rate_30", "rate_40",
              "rate_50", "rate_60", "rate_70", "resnt_rate", "non_resnt_rate", "fcst_1h_lvl", "fetched_at"]
CMRCL_COLS = ["data_time", "area_nm", "area_cd", "role", "cmrcl_lvl", "pay_cnt", "pay_amt_min", "pay_amt_max",
              "male_rate", "female_rate", "rate_10", "rate_20", "rate_30", "rate_40", "rate_50", "rate_60",
              "personal_rate", "corporation_rate", "fetched_at"]
FOOD_COLS = ["data_time", "area_nm", "role", "mid_ctgr", "lvl", "pay_cnt", "pay_amt_min", "pay_amt_max",
             "mct_cnt", "mct_month"]


def day_of(svc, data_time):
    # ppltn: '2026-12-01 15:35' / cmrcl: '20261201 1550'
    if svc == "ppltn":
        return data_time[:10]
    return f"{data_time[:4]}-{data_time[4:6]}-{data_time[6:8]}"


def norm_time(svc, data_time):
    if svc == "ppltn":
        return data_time
    return f"{day_of(svc, data_time)} {data_time[9:11]}:{data_time[11:13]}"


def rows_for(con):
    files = defaultdict(list)  # (day, name) -> rows
    for svc, area_nm, area_cd, role, data_time, fetched_at, js in con.execute(
            "SELECT svc, area_nm, area_cd, role, data_time, fetched_at, json FROM raw ORDER BY data_time, area_nm"):
        d = json.loads(js)
        day, t = day_of(svc, data_time), norm_time(svc, data_time)
        if svc == "ppltn":
            fc = d.get("FCST_PPLTN") or []
            files[(day, "ppltn.csv")].append([
                t, area_nm, area_cd, role, d.get("AREA_CONGEST_LVL"), d.get("AREA_PPLTN_MIN"), d.get("AREA_PPLTN_MAX"),
                d.get("MALE_PPLTN_RATE"), d.get("FEMALE_PPLTN_RATE"),
                *[d.get(f"PPLTN_RATE_{a}") for a in (0, 10, 20, 30, 40, 50, 60, 70)],
                d.get("RESNT_PPLTN_RATE"), d.get("NON_RESNT_PPLTN_RATE"),
                fc[0].get("FCST_CONGEST_LVL") if fc else None, fetched_at])
        else:
            files[(day, "cmrcl.csv")].append([
                t, area_nm, area_cd, role, d.get("AREA_CMRCL_LVL"), d.get("AREA_SH_PAYMENT_CNT"),
                d.get("AREA_SH_PAYMENT_AMT_MIN"), d.get("AREA_SH_PAYMENT_AMT_MAX"),
                d.get("CMRCL_MALE_RATE"), d.get("CMRCL_FEMALE_RATE"),
                *[d.get(f"CMRCL_{a}_RATE") for a in (10, 20, 30, 40, 50, 60)],
                d.get("CMRCL_PERSONAL_RATE"), d.get("CMRCL_CORPORATION_RATE"), fetched_at])
            for r in d.get("CMRCL_RSB") or []:
                if r.get("RSB_LRG_CTGR") == "음식·음료":
                    files[(day, "cmrcl_food.csv")].append([
                        t, area_nm, role, r.get("RSB_MID_CTGR"), r.get("RSB_PAYMENT_LVL"), r.get("RSB_SH_PAYMENT_CNT"),
                        r.get("RSB_SH_PAYMENT_AMT_MIN"), r.get("RSB_SH_PAYMENT_AMT_MAX"),
                        r.get("RSB_MCT_CNT"), r.get("RSB_MCT_TIME")])
    return files


def main():
    if not DB.exists():
        return
    con = sqlite3.connect(DB)
    header = {"ppltn.csv": PPLTN_COLS, "cmrcl.csv": CMRCL_COLS, "cmrcl_food.csv": FOOD_COLS}
    written = 0
    for (day, name), rows in rows_for(con).items():
        buf = io.StringIO()
        w = csv.writer(buf, lineterminator="\n")
        w.writerow(header[name])
        w.writerows(rows)
        text = buf.getvalue()
        path = OUT / day / name
        if path.exists() and path.read_text(encoding="utf-8") == text:
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        written += 1
    con.close()
    return written


if __name__ == "__main__":
    print("files written:", main())
