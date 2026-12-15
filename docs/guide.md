# 모니터링 안내

Python 3.11 이상 표준 라이브러리로 동작한다. 한국 영업일 오전 6시에 GitHub Actions에서 한 차례 수집한다. 06:30에 수집되지 않았으면 날짜를 지정해 실행을 요청한다. 지연 시 07:59까지 시작할 수 있다. [오전 뉴스레터와 장애 처리](newsletter.md) 참조.

## 근거와 한계

- [Apple FY2023 Supplier List](https://s203.q4cdn.com/367071867/files/doc_downloads/2024/04/Apple-Supplier-List.pdf) 2~26쪽의 187개 업체와 761개 업체·지역 조합을 사용한다. 제조 지원 거점이 포함될 수 있으며 현재 거래·공정·제품 공급을 보장하지 않는다.
- config/aliases.csv의 분야는 회사 단위 조사 후보이며 공장별 부품을 의미하지 않는다. 회사명, 별칭 및 일부 지역 현지명을 기사 제목과 피드 설명에서 대조한다. 현재 모든 사업장을 개별 검색하지는 않는다.
- 기업·산업지 피드와 지역별 뉴스 검색 결과를 사용한다. Google News 링크는 중계 주소일 수 있다. 원문과 재인용을 따로 확인한다. 오래된 기사, 원문 차단 및 검색 누락 가능성이 있다.
- 공급 차질 키워드와 업체·지역 일치 등으로 검토 순서를 정한다. 숫자 3은 먼저 확인할 후보이며 실제 피해나 출하 감소의 증거가 아니다.
- 수집 결과에는 기사 본문이나 유료 원문을 저장하지 않는다. 게시자·제목·링크·피드 날짜·매칭 결과를 저장한다. 날짜는 피드 수정일일 수도 있고 날짜만 제공된 경우 자정으로 표시될 수 있다.
- 한국시간 직전 영업일 06:00 이상, 당일 06:00 미만인 기사만 반영한다. 상대 시간 검색에 실행 지연에 따라 1~2시간을 더하고 피드 시각으로 엄격히 필터링한다. 날짜 미상은 출처별 건수로만 표시한다. 피드 보존 기간·결과 수 제한으로 장기 연휴 중 일부 기사가 누락될 수 있다. 동일 URL의 제목·매체·시각 변경은 별도 버전으로 남긴다.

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
