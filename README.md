# Apple MI · 공개정보 모니터링

iPhone, Mac, iPad 및 부품 공급망의 공개 신호를 매일 수집한다. 한국시간 02:00 본수집, 06:00 증분 수집, 07:00 분석, 08:00 뉴스레터 발송 목표. GitHub 예약 실행은 02:17·06:17 보완용이며 지연될 수 있다.

[뉴스레터 설정 및 복구](docs/newsletter.md) · [미리보기 및 테스트 발송](https://github.com/DummyDale/apple_mi/actions/workflows/newsletter.yml)

- [최근 수집일과 상태](exports/latest.json) · [날짜별 목록](exports/index.json) · [실행 기록](https://github.com/DummyDale/apple_mi/actions/workflows/daily.yml)
- [공급사와 주요 제조 지역](reference/suppliers.csv) · [사업장 상세](reference/facilities.csv) · [추가 근거](reference/updates.csv) · [출처](config/sources.json)
- [분석 일보](reports/daily) · [이슈 이력](reports/events) · [작성 양식](reports/STYLE.md) · [운영 설명](docs/guide.md)

날짜 폴더의 review.md는 기계적으로 정렬한 기사 후보 목록이다. AI가 원문을 검토한 결과는 별도의 reports 폴더에서 확인한다. 분석 파일이 없으면 검토 완료로 간주하지 않는다.

공개자료만 사용한다. 비공개 업무 자료, 계정 정보, 유료 원문은 등록하지 않는다.

## 오프라인 열람

[검색 화면 사용법](viewer/README.md) · [최신 ZIP 내려받기](https://github.com/DummyDale/apple_mi/archive/refs/heads/main.zip)

승인된 환경에서 ZIP을 가져오면 HTML 검색 화면과 SQLite가 생성된다. 도구에 외부 업로드 기능은 없다.

수집이 누락되면 오전 분석 작업에서 config/initial-run.txt를 당일 날짜로 한 번 갱신해 복구를 요청할 수 있다. 수집이 이미 완료된 날에는 중복 실행 시 수집 단계를 건너뛴다. 수동 재수집은 Actions에서 가능하다.
