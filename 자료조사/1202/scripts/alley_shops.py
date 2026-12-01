"""대상 장소 영역(121장소 폴리곤) 안의 영업 중 음식점 수·규모 집계.
입력: raw/area121 (WGS84), raw/localdata_food_jn_jg_sd.csv (EPSG:5174)
출력: out/alley_shops_summary.csv, out/alley_shops_list.csv
"""
import sys
from pathlib import Path
import pandas as pd, shapefile
from shapely.geometry import shape, Point
from shapely.ops import unary_union
from pyproj import Transformer
sys.stdout.reconfigure(encoding='utf-8')
BASE = Path(__file__).resolve().parents[1]
(BASE/'out').mkdir(exist_ok=True)
TARGET = ["광화문광장","광화문·덕수궁","보신각","DDP(동대문디자인플라자)","종로·청계 관광특구","익선동","인사동","서촌",
          "북촌한옥마을","북창동 먹자골목","덕수궁길·정동길","남대문시장","광장(전통)시장","명동 관광특구","동대문 관광특구","성수카페거리"]
r = shapefile.Reader(str(BASE/'raw/area121/area121'), encoding='utf-8')
polys = {rec['AREA_NM']: shape(s.__geo_interface__) for s, rec in zip(r.shapes(), r.records())}
missing = [t for t in TARGET if t not in polys]; print("missing polygons:", missing)

df = pd.read_csv(BASE/'raw/localdata_food_jn_jg_sd.csv', dtype=str)
df = df[df.TRDSTATEGBN == "01"].copy()
df["X"] = pd.to_numeric(df.X.str.strip(), errors='coerce'); df["Y"] = pd.to_numeric(df.Y.str.strip(), errors='coerce')
df = df.dropna(subset=["X","Y"])
tf = Transformer.from_crs("EPSG:5174", "EPSG:4326", always_xy=True)
df["lon"], df["lat"] = tf.transform(df.X.values, df.Y.values)
df["area_m2"] = pd.to_numeric(df.FACILTOTSCP, errors='coerce')

rows, lists = [], []
for t in TARGET:
    if t not in polys: continue
    p = polys[t]
    inside = df[[p.contains(Point(x, y)) for x, y in zip(df.lon, df.lat)]].copy()
    inside["AREA_NM"] = t; lists.append(inside)
    a = inside.area_m2
    rows.append({"장소": t, "영역_km2": round(p.area * (111.0*88.6), 3),  # 위도 37.5도 근사
                 "영업중_전체": len(inside), "일반음식점": (inside.kind=="일반음식점").sum(), "휴게음식점": (inside.kind=="휴게음식점").sum(),
                 "면적_중앙값_m2": round(a.median(),1), "면적_합계_m2": round(a.sum()), "면적결측": a.isna().sum(),
                 "상위업태": ", ".join(f"{k}({v})" for k, v in inside.UPTAENM.value_counts().head(4).items())})
s = pd.DataFrame(rows); print(s.to_string(index=False))
s.to_csv(BASE/'out/alley_shops_summary.csv', index=False, encoding='utf-8-sig')
pd.concat(lists)[["AREA_NM","kind","BPLCNM","UPTAENM","area_m2","RDNWHLADDR","SITEWHLADDR","lon","lat","APVPERMYMD"]].to_csv(
    BASE/'out/alley_shops_list.csv', index=False, encoding='utf-8-sig')
# 좌표 변환 점검: 주소에 '익선동'이 들어간 업소 중 익선동 폴리곤 안 비율
chk = df[df.SITEWHLADDR.fillna('').str.contains('익선동')]
print("check 익선동 주소 업소:", len(chk), "중 폴리곤 내부", sum(polys['익선동'].contains(Point(x,y)) for x,y in zip(chk.lon, chk.lat)))
