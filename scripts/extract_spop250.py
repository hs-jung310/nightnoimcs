"""OA-22784 250m 생활인구 월별 ZIP에서 물빛나루 19곳 격자와 주변 8개 격자만 추출한다.

사용: python scripts/extract_spop250.py data/raw/spop250/LOCAL_RESD_202610.zip [...]
출력: data/derived/spop250_naru_<YYYYMM>.csv (일자, 시간, 거점, 역할, 격자, 생활인구)
  역할: site = 거점 격자, ring = 주변 8개 격자 (3x3에서 가운데 제외)
비식별 값 '*'(3명 이하)는 빈칸으로 둔다.
"""

from __future__ import annotations

import csv
import io
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "derived"

# 자료조사/1126/물빛나루_딥다이브/C_열린데이터매핑.md 2-1절의 250m CELL_ID
SITES = {
    1: "다사50255350", 2: "다사49254275", 3: "다사52005550", 4: "다사47754300",
    5: "다사64754050", 6: "다사47755375", 7: "다사48255500", 8: "다사71005025",
    9: "다사44504500", 10: "다사62255725", 11: "다사58506050", 12: "다사57255450",
    13: "다사59754250", 14: "다사61506100", 15: "다사66754200", 16: "다사48256050",
    17: "다사59004100", 18: "다사58755325", 19: "다사59755875",
}


def neighbors(cell: str) -> list[str]:
    prefix, x, y = cell[:2], int(cell[2:6]), int(cell[6:10])
    return [f"{prefix}{x + dx:04d}{y + dy:04d}"
            for dx in (-25, 0, 25) for dy in (-25, 0, 25) if (dx, dy) != (0, 0)]


def build_lookup() -> dict[str, list[tuple[int, str]]]:
    look: dict[str, list[tuple[int, str]]] = {}
    for site, cell in SITES.items():
        look.setdefault(cell, []).append((site, "site"))
        for n in neighbors(cell):
            look.setdefault(n, []).append((site, "ring"))
    return look


def extract(zip_path: Path) -> Path:
    look = build_lookup()
    ym = zip_path.stem.split("_")[-1]
    OUT.mkdir(parents=True, exist_ok=True)
    out = OUT / f"spop250_naru_{ym}.csv"
    n = 0
    with zipfile.ZipFile(zip_path) as z, out.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["date", "hour", "site", "role", "cell", "pop"])
        for name in sorted(z.namelist()):
            if not name.endswith(".csv"):
                continue
            with z.open(name) as raw:
                for line in io.TextIOWrapper(raw, encoding="cp949", errors="replace"):
                    # 빠른 필터: 4번째 필드(격자)만 잘라 본다
                    parts = line.split(",", 5)
                    if len(parts) < 5:
                        continue
                    cell = parts[3].strip('"')
                    hits = look.get(cell)
                    if not hits:
                        continue
                    date, hour = parts[0].strip('"'), parts[1].strip('"')
                    pop = parts[4].strip('"')
                    pop = "" if pop == "*" else pop
                    for site, role in hits:
                        w.writerow([date, hour, site, role, cell, pop])
                        n += 1
            print(f"  {name}", file=sys.stderr)
    print(f"{out.relative_to(ROOT)}: {n}행", file=sys.stderr)
    return out


if __name__ == "__main__":
    for p in sys.argv[1:]:
        extract(Path(p))
