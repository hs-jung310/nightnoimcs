import sys
from pathlib import Path
import pandas as pd, matplotlib
matplotlib.use("Agg"); import matplotlib.pyplot as plt
plt.rcParams["font.family"] = "Malgun Gothic"; plt.rcParams["axes.unicode_minus"] = False
BASE = Path(__file__).resolve().parents[1]
d = pd.read_csv(BASE/"out/festa_lpop_daily.csv", parse_dates=["date"])
grp = {"축제장 동(사직동·종로1~4가)": [11110530, 11110615],
       "배후 골목 동(서촌·북촌·광장시장·남대문·을지로)": [11110515, 11110540, 11110600, 11110630, 11140540, 11140605]}
fig, ax = plt.subplots(figsize=(10, 4.5))
for (label, codes), color in zip(grp.items(), ["#d1495b", "#00798c"]):
    s = d[d.dong.isin(codes)].groupby("date")["pop"].sum()
    base = s[(s.index >= "2025-11-14") & (s.index <= "2025-12-11")].mean()
    (s / base * 100).rolling(7, center=True, min_periods=4).mean().plot(ax=ax, label=label, color=color, lw=2)
ax.axvspan(pd.Timestamp("2025-12-12"), pd.Timestamp("2026-01-04"), color="#edae49", alpha=0.25, label="2025 서울윈터페스타")
ax.axhline(100, color="gray", lw=0.8, ls="--")
ax.set_title("저녁(18~22시) 생활인구, 직전 4주 평균=100, 7일 이동평균")
ax.set_ylabel("지수"); ax.set_xlabel(""); ax.legend(loc="upper left", fontsize=9)
ax.text(0.99, -0.16, "자료: 서울 열린데이터광장 행정동 단위 서울 생활인구(내국인, OA-14991)", transform=ax.transAxes, ha="right", fontsize=8, color="gray")
fig.tight_layout(); fig.savefig(BASE/"out/festa_lpop_chart.png", dpi=150)
print("saved")
