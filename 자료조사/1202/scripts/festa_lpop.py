"""2025 서울윈터페스타(2025.12.12~2026.1.4) 기간 vs 직전 4주(2025.11.14~12.11) 저녁(18~22시) 생활인구 비교.
입력: raw/lpop/LP_2025{11,12}.zip, LP_202601.zip (OA-14991 행정동 생활인구)
출력: out/festa_lpop_dong.csv, out/festa_lpop_daily.csv
"""
import sys, zipfile
from pathlib import Path
import pandas as pd
sys.stdout.reconfigure(encoding='utf-8')
BASE = Path(__file__).resolve().parents[1]
DONG = {  # 코드: (이름, 구분)
 11110530: ("사직동(광화문광장)", "축제장"), 11140520: ("소공동(서울광장·청계천 시작)", "축제장"), 11140590: ("광희동(DDP)", "축제장"),
 11110615: ("종로1·2·3·4가동(보신각·청계천+익선·인사)", "혼합"),
 11110515: ("청운효자동(서촌)", "배후골목"), 11110540: ("삼청동(북촌)", "배후골목"), 11110600: ("가회동(북촌)", "배후골목"),
 11110630: ("종로5·6가동(광장시장)", "배후골목"), 11140540: ("회현동(남대문시장)", "배후골목"), 11140550: ("명동", "배후골목"),
 11140605: ("을지로동", "배후골목"),
 11440660: ("서교동(홍대)", "대조군"), 11680640: ("역삼1동(강남역)", "대조군"), 11200660: ("성수1가2동", "대조군"),
}
frames = []
for f in ["LP_202511.zip", "LP_202512.zip", "LP_202601.zip"]:
    z = zipfile.ZipFile(BASE/"raw/lpop"/f)
    df = pd.read_csv(z.open(z.namelist()[0]), encoding="utf-8-sig", usecols=[0,1,2,3], index_col=False)
    df.columns = ["date","hour","dong","pop"]
    frames.append(df)
df = pd.concat(frames)
df["date"] = pd.to_datetime(df.date.astype(str))
seoul = df[df.hour.between(18,22)].groupby("date")["pop"].sum().rename("서울전체")
df = df[df.dong.isin(DONG) & df.hour.between(18,22)]
eve = df.groupby(["dong","date"])["pop"].mean().reset_index()   # 저녁 5시간 평균
eve["dow"] = eve.date.dt.dayofweek

FESTA = (pd.Timestamp("2025-12-12"), pd.Timestamp("2026-01-04"))
BASE_P = (pd.Timestamp("2025-11-14"), pd.Timestamp("2025-12-11"))
def period(d):
    if FESTA[0] <= d <= FESTA[1]: return "festa"
    if BASE_P[0] <= d <= BASE_P[1]: return "base"
eve["period"] = eve.date.map(period)
eve = eve.dropna(subset=["period"])
# 요일 구성 차이를 없애려고 요일별 평균을 낸 뒤 다시 평균
g = eve.groupby(["dong","period","dow"])["pop"].mean().groupby(["dong","period"]).mean().unstack()
sg = seoul.reset_index(); sg["period"] = sg.date.map(period); sg["dow"] = sg.date.dt.dayofweek
sg = sg.dropna(subset=["period"]).groupby(["period","dow"])["서울전체"].mean().groupby("period").mean()
seoul_chg = sg["festa"]/sg["base"]-1
out = pd.DataFrame({"행정동": [DONG[c][0] for c in g.index], "구분": [DONG[c][1] for c in g.index],
                    "평시_저녁평균": g["base"].round(0).values, "축제기간_저녁평균": g["festa"].round(0).values})
out["증감률_%"] = ((g["festa"]/g["base"]-1)*100).round(1).values
out["서울전체대비_%p"] = (out["증감률_%"] - seoul_chg*100).round(1)
out = out.sort_values(["구분","증감률_%"], ascending=[True, False])
print(f"서울 전체 저녁 생활인구 증감률: {seoul_chg*100:.1f}%")
print(out.to_string(index=False))
(BASE/"out").mkdir(exist_ok=True)
out.to_csv(BASE/"out/festa_lpop_dong.csv", index=False, encoding="utf-8-sig")
eve.assign(name=eve.dong.map(lambda c: DONG[c][0])).to_csv(BASE/"out/festa_lpop_daily.csv", index=False, encoding="utf-8-sig")
# 주말(금·토) 피크만 따로
pk = eve[eve.dow.isin([4,5])].groupby(["dong","period"])["pop"].mean().unstack()
print("\n[금·토 저녁만]"); print(((pk["festa"]/pk["base"]-1)*100).round(1).rename(index=lambda c: DONG[c][0]).to_string())
