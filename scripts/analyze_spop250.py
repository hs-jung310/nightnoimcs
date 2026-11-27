"""extract_spop250.py 결과로 거점별 야간 생활인구 지표를 계산한다.

지표 (월 평균, 1시간 평균 인구):
  night  = 19~22시대(19:00~22:59) 평균     day = 12~15시대 평균
  site   = 거점 격자, ring = 주변 8개 격자의 격자당 평균
  한 격자가 여러 행정동에 걸치면 행이 나뉘므로 (일자, 시간, 격자)별로 합친다.
  '*'(3명 이하)는 0으로 본다.
출력: data/derived/naru_night_summary.csv 와 표준출력 표
"""

from __future__ import annotations

import csv
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DER = ROOT / "data" / "derived"
MONTHS = ["202510", "202607", "202610"]
NIGHT = {"19", "20", "21", "22"}
DAY = {"12", "13", "14", "15"}


def load(ym: str):
    # (site, role, cell, date, hour) -> pop 합계
    cellpop: dict[tuple, float] = defaultdict(float)
    weekend: dict[str, bool] = {}
    with (DER / f"spop250_naru_{ym}.csv").open(encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            key = (int(r["site"]), r["role"], r["cell"], r["date"], r["hour"])
            cellpop[key] += float(r["pop"]) if r["pop"] else 0.0
    return cellpop


def summarize(cellpop):
    # (site, role, band) -> list of per-cell-hour values
    acc: dict[tuple, list[float]] = defaultdict(list)
    for (site, role, cell, date, hour), v in cellpop.items():
        band = "night" if hour in NIGHT else "day" if hour in DAY else None
        if band:
            acc[(site, role, band)].append(v)
    return {k: sum(v) / len(v) for k, v in acc.items()}


def main() -> None:
    res = {ym: summarize(load(ym)) for ym in MONTHS}
    out = DER / "naru_night_summary.csv"
    cols = ["site"]
    for ym in MONTHS:
        cols += [f"{ym}_site_night", f"{ym}_site_day", f"{ym}_ring_night"]
    cols += ["yoy_site_night_pct", "yoy_ring_night_pct", "did_pp"]
    rows = []
    for site in range(1, 20):
        row = {"site": site}
        for ym in MONTHS:
            s = res[ym]
            row[f"{ym}_site_night"] = round(s.get((site, "site", "night"), 0), 1)
            row[f"{ym}_site_day"] = round(s.get((site, "site", "day"), 0), 1)
            row[f"{ym}_ring_night"] = round(s.get((site, "ring", "night"), 0), 1)
        a0, a1 = row["202510_site_night"], row["202610_site_night"]
        r0, r1 = row["202510_ring_night"], row["202610_ring_night"]
        ys = (a1 / a0 - 1) * 100 if a0 else float("nan")
        yr = (r1 / r0 - 1) * 100 if r0 else float("nan")
        row["yoy_site_night_pct"] = round(ys, 1)
        row["yoy_ring_night_pct"] = round(yr, 1)
        row["did_pp"] = round(ys - yr, 1)
        rows.append(row)
    with out.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)
    hdr = f"{'#':>2} | {'25.10야간':>9} {'26.07야간':>9} {'26.10야간':>9} {'26.10낮':>8} {'주변26.10':>9} | {'거점YoY%':>8} {'주변YoY%':>8} {'차이pp':>7}"
    print(hdr)
    for r in rows:
        print(f"{r['site']:>2} | {r['202510_site_night']:>9} {r['202607_site_night']:>9} {r['202610_site_night']:>9} "
              f"{r['202610_site_day']:>8} {r['202610_ring_night']:>9} | {r['yoy_site_night_pct']:>8} "
              f"{r['yoy_ring_night_pct']:>8} {r['did_pp']:>7}")
    print(f"\n저장: {out.relative_to(ROOT)}", file=sys.stderr)


if __name__ == "__main__":
    main()
