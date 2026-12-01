# 실시간 도시데이터 수집기

서울 실시간 도시데이터의 **실시간 인구(5분)**와 **실시간 상권(10분)**을 대상 17곳에 대해 계속 쌓는다.
실시간 API는 과거 데이터를 주지 않으므로, 축제 전 평시와 축제 기간(2026.12.11~) 데이터를 직접 확보하려는 것이다.

## 구성
- `collect.py`: 한 번 실행하면 대상 장소를 한 바퀴 호출하고 끝난다. 키는 프로젝트 루트 `.env`의 `open_api_key`
- `data/citydata.sqlite`: 적재 DB
  - `raw`: svc(ppltn/cmrcl), area_nm, role(festa/alley), data_time(데이터 기준 시각), fetched_at, level(단계), val_min/val_max(인구 범위 또는 결제금액 범위), cnt(결제 건수), json(원본 응답)
  - `errors`: 호출 실패 기록
  - 같은 장소·같은 data_time은 한 번만 저장
- `data/collect.log`: 실행마다 한 줄 (신규 행 수, 오류 수)
- `export.py`: DB를 **팀 공유용 일자별 CSV**로 내보낸다. `collect.py`가 매시 첫 실행 때 자동 호출

## 팀 공유
- **git에 올리는 것:** `export/YYYY-MM-DD/` 아래 CSV 3종 (분석은 이것만 쓰면 된다)
  - `ppltn.csv`: 실시간 인구 (혼잡도, 추정인구 범위, 성·연령·거주 비율, 1시간 뒤 예측 혼잡도)
  - `cmrcl.csv`: 실시간 상권 (상권 단계, 결제 건수, 결제금액 범위, 성·연령 비율)
  - `cmrcl_food.csv`: 상권 중 음식·음료 업종(한식, 제과/커피/패스트푸드 등) 중분류별 단계·건수·금액·가맹점 수
  - 시각(`data_time`)은 모두 `YYYY-MM-DD HH:MM` 형식. 하루 약 2MB
- **git에 올리지 않는 것:** `data/` (SQLite 원본, 로그). 원본 JSON이 필요하면 수집 PC에서 직접 받는다
- 지난 날짜 파일은 다시 쓰지 않으므로, 커밋할 때는 새 날짜 폴더와 오늘 폴더만 바뀐다

## 실행
- Windows 작업 스케줄러 작업 **`NightSeoulCitydataCollector`**가 5분마다 `pythonw -I collect.py`를 실행한다 (2026.12.1 16:08 등록, 70일간 반복).
- 상권은 10분 갱신이라 짝수 5분 슬롯에서만 호출한다. 하루 호출 수는 약 7,000회.
- **PC가 켜져 있고 절전 상태가 아니어야 수집된다.** 절전 중 빠진 구간은 복구할 수 없다.

```powershell
# 상태 확인
Get-ScheduledTaskInfo -TaskName NightSeoulCitydataCollector
# 중지 / 재개 / 삭제
Disable-ScheduledTask -TaskName NightSeoulCitydataCollector
Enable-ScheduledTask  -TaskName NightSeoulCitydataCollector
Unregister-ScheduledTask -TaskName NightSeoulCitydataCollector -Confirm:$false
```

## 대상 장소
| 구분 | 장소 (상권 데이터 없는 곳은 *) |
|---|---|
| 축제장 측 | 광화문광장*, 광화문·덕수궁, 보신각, DDP(동대문디자인플라자), 종로·청계 관광특구, 뚝섬한강공원* |
| 골목 측 | 익선동, 인사동, 서촌, 북촌한옥마을, 북창동 먹자골목, 덕수궁길·정동길, 남대문시장, 광장(전통)시장, 명동 관광특구, 동대문 관광특구, 성수카페거리 |

서울광장은 API 장소 목록에 없다.

## 데이터 특성 (첫 수집에서 확인)
- 인구 데이터 시각은 호출 시점보다 약 30분 늦다 (16:07 호출 → 15:35 데이터).
- 상권 결제금액은 구간값(MIN/MAX)이고, 신한카드 **내국인** 결제만 반영한다.
- 상권 단계는 "최근 4주 같은 요일·같은 시간대 평균 대비"다. 절대 매출이 아니다.
