# 모니터링 안내

Python 3.11 이상 표준 라이브러리로 동작한다. 매일 한 번 GitHub Actions에서 수집한다. 수동 복구는 Actions → Daily public news → Run workflow에서 실행한다. 실행 자체가 누락되면 다음 실행에서 각 피드가 여전히 제공하는 기사만 복구할 수 있다.

## 근거와 한계

- [Apple FY2023 Supplier List](https://s203.q4cdn.com/367071867/files/doc_downloads/2024/04/Apple-Supplier-List.pdf) 2~26쪽의 187개 업체와 761개 업체·지역 조합을 사용한다. 제조 지원 거점이 포함될 수 있으며 현재 거래·공정·제품 공급을 보장하지 않는다.
- config/aliases.csv의 분야는 회사 단위 조사 후보이며 공장별 부품을 의미하지 않는다. 회사명, 별칭 및 일부 지역 현지명을 기사 제목과 피드 설명에서 대조한다. 현재 모든 사업장을 개별 검색하지는 않는다.
- 기업·산업지 피드와 지역별 뉴스 검색 결과를 사용한다. Google News 링크는 중계 주소일 수 있다. 원문과 재인용을 따로 확인한다. 오래된 기사, 원문 차단 및 검색 누락 가능성이 있다.
- 공급 차질 키워드와 업체·지역 일치 등으로 검토 순서를 정한다. 숫자 3은 먼저 확인할 후보이며 실제 피해나 출하 감소의 증거가 아니다.
- 수집 결과에는 기사 본문이나 유료 원문을 저장하지 않는다. 게시자·제목·링크·피드 날짜·매칭 결과를 저장한다. 날짜는 피드 수정일일 수도 있고 날짜만 제공된 경우 자정으로 표시될 수 있다.
- 피드에 남은 최근 30일 이내 항목과 날짜 미상 항목을 검사한다. 검색 쿼리는 최근 7일이다. 동일 URL의 제목·매체·시각 변경은 별도 버전으로 남긴다. 본문만 수정된 경우나 예전 값으로 되돌린 경우는 놓칠 수 있다. 서로 다른 매체가 인용한 동일 주장은 분석 단계에서 확인한다.

## 파일 형식

- exports/index.json의 날짜별 SHA-256은 반입 누락과 변경 확인용이다. 서명이나 원문 신뢰도를 보증하지 않는다.
- exports/YYYY-MM-DD/news.jsonl은 수집일별 신규·수정 기록이다. id와 version으로 중복 반입을 막는다. feed_date와 observed는 각각 피드 날짜와 관측 시각이다.
- headlines.jsonl은 당일 동일 매체·제목·날짜를 묶은 검토용 목록이다. review.md는 상위 40건만 표시한다.
- status.json의 error는 요청 또는 파싱 실패, stale은 최근 피드 날짜 지연, undated는 날짜 미제공이다. 비정기 Sony 공지에는 일주일 지연 기준을 적용하지 않는다. 장애가 있어도 정상 자료를 보존한다.
- reports/daily 및 reports/weekly에는 실제 확인한 근거만 기록한다. 원문 미확인, 추정, 반론과 확인 범위를 구분한다.

## 점검 명령

```
python -m unittest discover -s tests -v
python src/collect.py
python src/status.py
```

## 사업장·이슈 근거

- reference/facilities.csv · 공장명, 공정, 가동·건설·협력 단계, Apple 적용 근거, 현지 별칭과 원문.
- 기사 facilities 값은 공장명 또는 별칭의 텍스트 일치다. 해당 공장의 생산 차질은 원문에서 확인한다.
- reports/events의 일별 JSONL · 주제별 신규·변경·정정·복구·종료. 필드와 보고 양식은 [작성 지침](../reports/STYLE.md) 참조.
- 발간 감시는 공개 검색과 공개 카탈로그를 사용한다. 유료 원문 접근과 발간 전수 확인은 별도.

## 검색 범위와 포화 점검

- 하루 한 번 실행. `when:7d`는 매 실행 시 최근 7일을 다시 조회하는 검색 조건. 실행 누락 시 일부 보완 가능. 상위 결과 교체·피드 상한에 따른 누락 가능.
- 100건 이상 수신 시 `saturated=true`. 신규 저장 건수와 별개. 직접 피드도 같은 기준 표시. 실제 누락량은 확인 불가.
- 2026년 12월 7·8·9일 수신 건수 기준, Sales·Chips 및 직접 피드 9to5Mac 각각 100/100/100. Battery 미운영/미운영/100. 나머지 검색은 운영일 모두 100건 미만.
- Sales는 제품별, Chips는 업체군별 분리. 검색당 80건 이하 목표. 반복 초과 시 검색어 재조정. 소비자 반응은 영·한·중 별도 검색.
- search_expires는 한국시간 종료일 포함. 다음 날부터 요청과 상태 집계에서 제외. Battery 종료일 2026-12-31.
- India 수신 1/2/1건, Vietnam 5/3/4건. 양쪽 모두 신규 0건. 비교 후보만 제시하며 현재 검색 유지.
  - India 후보 · ("Tata Electronics" OR Foxconn OR Pegatron) (iPhone OR assembly OR shutdown OR ramp)
  - Vietnam 후보 · ("LG Innotek" OR Foxconn OR Luxshare) ("nhà máy" OR "sản xuất" OR "mất điện" OR Apple)
