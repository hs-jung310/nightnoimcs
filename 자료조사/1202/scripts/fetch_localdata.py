"""종로·중구·성동구 일반음식점(072404)·휴게음식점(072405) 인허가 정보를 내려받아 CSV로 저장."""
import json, sys, time, urllib.request
from pathlib import Path
import pandas as pd
sys.stdout.reconfigure(encoding='utf-8')
ROOT = Path(__file__).resolve().parents[3]
OUT = Path(__file__).resolve().parents[1] / "raw"
key = [l.split('=',1)[1].strip() for l in (ROOT/'.env').read_text(encoding='utf-8').splitlines() if l.startswith('open_api_key=')][0]
GU = {"JN": "종로구", "JG": "중구", "SD": "성동구"}
KIND = {"072404": "일반음식점", "072405": "휴게음식점"}
frames = []
for kc, kn in KIND.items():
    for gc, gn in GU.items():
        svc = f"LOCALDATA_{kc}_{gc}"
        start, rows = 1, []
        while True:
            u = f"http://openapi.seoul.go.kr:8088/{key}/json/{svc}/{start}/{start+999}/"
            d = json.loads(urllib.request.urlopen(u, timeout=60).read().decode('utf-8'))[svc]
            rows += d.get("row", [])
            total = d["list_total_count"]
            start += 1000
            if start > total: break
            time.sleep(0.2)
        df = pd.DataFrame(rows); df["kind"] = kn; df["gu"] = gn
        print(svc, total, len(df), (df.TRDSTATEGBN == "01").sum(), "영업중")
        frames.append(df)
all_ = pd.concat(frames)
all_.to_csv(OUT / "localdata_food_jn_jg_sd.csv", index=False, encoding="utf-8-sig")
print("saved", len(all_))
