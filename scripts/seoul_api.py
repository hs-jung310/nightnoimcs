"""서울 열린데이터광장 Open API 조회 스크립트 (표준 라이브러리만 사용).

인증키는 프로젝트 루트의 .env 파일에서 SEOUL_API_KEY 값을 읽습니다.
키가 없으면 공개 샘플키(sample)로 호출하며, 이때는 최대 5건만 받습니다.

사용 예:
    python scripts/seoul_api.py list                          # 준비된 프리셋 보기
    python scripts/seoul_api.py preset naru                   # 물빛나루 19곳 위치·운영정보
    python scripts/seoul_api.py preset sales 20262            # 상권 추정매출 (2026년 2분기)
    python scripts/seoul_api.py call waterFerryLanding        # 서비스명으로 직접 호출
    python scripts/seoul_api.py call VwsmTrdarSelngQq 20262 --max 2000

결과는 data/raw/<서비스명>_<인자>_<날짜시각>.json 과 .csv 로 저장됩니다.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = ROOT / "data" / "raw"
BASE_URL = "http://openapi.seoul.go.kr:8088"
PAGE_SIZE = 1000  # 서울 Open API의 1회 최대 요청 건수
SAMPLE_KEY = "sample"
SAMPLE_LIMIT = 5

# 자료조사/1126/물빛나루_딥다이브/C_열린데이터매핑.md 에서 확인한 서비스명
PRESETS = {
    "naru": {
        "service": "waterFerryLanding",
        "desc": "OA-23011 서울물빛나루 위치·운영정보 (19건, 매일 갱신)",
        "args_help": "(인자 없음)",
    },
    "sales": {
        "service": "VwsmTrdarSelngQq",
        "desc": "OA-15572 상권 추정매출 (분기, 시간대별 매출 포함)",
        "args_help": "기준년분기 예: 20262",
    },
    "spop": {
        "service": "Se250MSpopLocalResd",
        "desc": "OA-22784 250m 격자 생활인구 (API는 4일 전 하루치, 약 25만 건)",
        "args_help": "(인자 없음) — 월별 분석은 파일 다운로드를 권장",
    },
    "stay": {
        "service": "seoulStayOpenNative",
        "desc": "OA-22892 250m 격자 체류인구 (API는 5일 전 하루치)",
        "args_help": "(인자 없음) — 월별 분석은 파일 다운로드를 권장",
    },
    "sdot-people": {
        "service": "IotVdata018",
        "desc": "OA-15964 S-DoT 유동인구 (최근 1개월, 10분 단위)",
        "args_help": "명세서의 선택 인자 (센서·날짜 필터)",
    },
    "sdot-env": {
        "service": "IotVdata017",
        "desc": "OA-15969 S-DoT 환경정보 (소음·조도 등, 1시간 단위)",
        "args_help": "명세서의 선택 인자 (센서·날짜 필터)",
    },
    "river": {
        "service": "ListRiverStageService",
        "desc": "OA-1167 하천 수위 현황 (최신값)",
        "args_help": "하천명 (선택)",
    },
    "rain": {
        "service": "ListRainfallService",
        "desc": "OA-1168 강우량 정보 (10분 단위)",
        "args_help": "구청명, 일자 (선택)",
    },
    "nightspot": {
        "service": "viewNightSpot",
        "desc": "OA-22579 서울시 야경명소 정보",
        "args_help": "(인자 없음)",
    },
}


def load_env() -> dict[str, str]:
    env = {}
    path = ROOT / ".env"
    if not path.exists():
        return env
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        env[k.strip()] = v.strip().strip('"').strip("'")
    return env


def get_key() -> str:
    key = load_env().get("SEOUL_API_KEY", "")
    if not key or key == "여기에_인증키":
        print("[안내] .env 에 SEOUL_API_KEY 가 없어 샘플키로 호출합니다 (최대 5건).", file=sys.stderr)
        return SAMPLE_KEY
    return key


def fetch_page(key: str, service: str, start: int, end: int, args: list[str]) -> dict:
    parts = [key, "json", service, str(start), str(end)] + [urllib.parse.quote(a) for a in args]
    url = f"{BASE_URL}/" + "/".join(parts) + "/"
    for attempt in range(3):
        try:
            with urllib.request.urlopen(url, timeout=60) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except (urllib.error.URLError, TimeoutError) as e:
            if attempt == 2:
                raise RuntimeError(f"요청 실패: {e}") from e
            time.sleep(2 * (attempt + 1))
    raise AssertionError("unreachable")


def unwrap(data: dict, service: str) -> tuple[int, list[dict]]:
    """응답에서 (전체 건수, 행 목록)을 꺼낸다. 오류 코드면 예외."""
    body = data.get(service)
    result = (body or data).get("RESULT", {})
    code = result.get("CODE", "")
    if code == "INFO-200":  # 해당하는 데이터가 없음
        return 0, []
    if body is None or not code.startswith("INFO-000"):
        raise RuntimeError(f"API 오류 {code}: {result.get('MESSAGE', data)}")
    return int(body.get("list_total_count", 0)), body.get("row", [])


def fetch_all(service: str, args: list[str], max_rows: int | None) -> list[dict]:
    key = get_key()
    limit = SAMPLE_LIMIT if key == SAMPLE_KEY else max_rows
    rows: list[dict] = []
    start = 1
    total = None
    while True:
        end = start + PAGE_SIZE - 1
        if limit is not None:
            end = min(end, limit)
        total_now, page = unwrap(fetch_page(key, service, start, end, args), service)
        total = total_now if total is None else total
        rows.extend(page)
        print(f"  {service}: {len(rows)}/{total} 건", file=sys.stderr)
        if not page or len(rows) >= total or (limit is not None and len(rows) >= limit):
            break
        start = end + 1
        time.sleep(0.2)
    return rows


def save(service: str, args: list[str], rows: list[dict]) -> Path:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M")
    suffix = ("_" + "_".join(args)) if args else ""
    base = RAW_DIR / f"{service}{suffix}_{stamp}"
    base.with_suffix(".json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    if rows:
        fields = list(dict.fromkeys(k for r in rows for k in r))
        # utf-8-sig: 엑셀에서 한글이 깨지지 않도록 BOM 포함
        with base.with_suffix(".csv").open("w", encoding="utf-8-sig", newline="") as f:
            w = csv.DictWriter(f, fieldnames=fields)
            w.writeheader()
            w.writerows(rows)
    return base


def main() -> None:
    p = argparse.ArgumentParser(description="서울 열린데이터광장 Open API 조회")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list", help="프리셋 목록")
    pp = sub.add_parser("preset", help="프리셋으로 호출")
    pp.add_argument("name", choices=PRESETS)
    pp.add_argument("args", nargs="*")
    pp.add_argument("--max", type=int, default=None, help="최대 건수")
    pc = sub.add_parser("call", help="서비스명으로 직접 호출")
    pc.add_argument("service")
    pc.add_argument("args", nargs="*")
    pc.add_argument("--max", type=int, default=None, help="최대 건수")
    a = p.parse_args()

    if a.cmd == "list":
        for name, info in PRESETS.items():
            print(f"{name:12} {info['service']:24} {info['desc']}\n{'':37} 인자: {info['args_help']}")
        return

    service = PRESETS[a.name]["service"] if a.cmd == "preset" else a.service
    try:
        rows = fetch_all(service, a.args, a.max)
    except RuntimeError as e:
        sys.exit(f"[오류] {e}")
    base = save(service, a.args, rows)
    print(f"저장: {base.relative_to(ROOT)}.json / .csv ({len(rows)}건)")


if __name__ == "__main__":
    main()
