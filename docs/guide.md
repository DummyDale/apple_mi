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

## 검색 목적

| 축 | 검색 이름 | 확인할 변화 |
|---|---|---|
| 전략 | Strategy, Roadmap Analysts | 출시·가격 결정, 모델 로드맵과 전망 |
| 전략·시장 | Services | 서비스 가격·기능·가입자·규제 |
| 시장 | Sales iPhone, Sales Mac, Sales iPad, IB Builds, Research Releases | 제품별 출하·판매 지표와 조사·생산 전망 |
| 시장 | Consumer | 품질·리콜·리뷰 |
| 벤더 | Apple Silicon, Chips | Apple SoC·파운드리·패키징 |
| 벤더 | Modem RF, Image Sensor, Display Driver PMIC | 모뎀·연결성, 이미지센서, 구동칩·전력관리 |
| 복수 | Korea Apple, China Apple | 현지어 제품 발표·판매 및 핵심 칩 |
| 벤더 | Suppliers, Korea, Taiwan, China | 주요 공급사 생산·투자 |
| 벤더 | Japan, Japan JV, US Facilities | Apple·제품 연관 사업장 |
| 벤더 | India, Vietnam | Tata Electronics·Foxconn·LG Innotek·Luxshare의 Apple 관련 활동 |
| 벤더 | Battery | 사건 추적. 설정한 KST 종료일 다음 날부터 제외 |

검색당 목표는 80건 이하다. 피드 원항목이 100개 이상이면 상태에 `saturated: true`를 표시한다. 신규 저장 건수와 구분한다.

## 원문 링크 상태

origin_resolved는 이번 실행에서 직접 기사 주소를 저장한 신규 레코드 수다. origin_relay_skipped는 기존 origin_failed와 같은 값(신규 수 − origin_resolved)이다. 중계 경로 외에도 홈페이지·목록 등 직접 기사 주소가 비어 있는 항목을 포함하므로 Google 중계만의 건수로 해석하지 않는다.

## 출처·사건 분류

신규 news 레코드의 tier는 확인된 발행 도메인 기준 primary / research / press / unrated이며, evidence_level은 공식 / 리포트 / 보도 / 루머의 자동 검토 초안이다. 미등록·중계 출처는 보수적으로 처리한다. 같은 제목이 여러 번 실려도 독립 근거 수를 뜻하지 않는다.

title_key는 매체 접미사·띄어쓰기·문장부호를 정규화한 제목의 해시다. event_key는 날짜·축·제품·title_key가 일치하는 보수적인 재인용 후보 묶음이다. 제목이 다른 동일 사건은 편집 단계에서 확인한다. outlets는 수집 시점까지 같은 날 같은 묶음에서 관측된 매체 도메인(없으면 피드 매체명)의 배열이다. 지난 레코드는 소급 수정하지 않는다.

## 수치 파일

새 배치의 metrics.jsonl에는 공식 수치만 저장한다. 같은 관측값은 최초 수집 또는 정정 때만 추가한다. 하루에 변화가 없으면 빈 파일이 정상이다. status.json의 metric_sources는 자동 조회 상태이고 new_metrics는 검증된 제품별 수치도 포함한 신규 버전 수다. 수치 출처 장애가 뉴스 coverage를 바꾸지 않는다.

| 필드 | 의미 |
|---|---|
| schema, id, version, previous | 스키마 1. 출처·기업·지표·제품·지역·기간·단위를 식별하며 정정 시 이전 버전을 참조 |
| source, url, observed | mops 또는 apple_ir, 공식 근거 URL, 타임존 포함 수집 시각 |
| entity, metric, product, region | 종목 코드, revenue, 제품 또는 all, global(연결 기준) |
| period, period_type, period_end | YYYY-MM 또는 FYyyyy-Qn, month 또는 fiscal_quarter, 종료일 |
| value, unit, currency, evidence_level | 십진 문자열, currency_unit, TWD 또는 USD, 공식 |

MOPS는 TWSE 공개 월매출에서 2330·2317·2382·3008·4938의 당월 금액(천 대만달러)을 대만달러로 환산한다. 자료년월은 민국 연도 기준이다. 연결 매출 중 Apple 기여분을 추정하지 않는다.

Apple은 Company News에서 최신 분기 실적 발표를 찾아 회계기간과 발표문에 명시된 연결 매출(발표 정밀도)을 읽는다. 제품별 매출은 공식 재무표의 3개월 열을 확인한 reference/apple_ir_categories.csv에서 보완한다. 새 분기의 제품별 수치는 재무표 검증 후 추가한다. 본문과 PDF 원본은 저장하지 않는다.
