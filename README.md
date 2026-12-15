# Apple MI · 공개정보 모니터링

한국 영업일 06:00에 iPhone·Mac·iPad와 부품 공급망의 공개 기사를 한 번 수집한다. 06:30에 수집 여부를 점검하고 미수집 시에만 직접 실행을 요청한다. 직전 영업일 06:00부터 당일 06:00 직전까지를 포함한다. 한국시간 07:00 분석, 08:00 발송 목표. GitHub 예약 실행은 지연될 수 있다.

[뉴스레터 설정 및 복구](docs/newsletter.md) · [미리보기 및 테스트 발송](https://github.com/DummyDale/apple_mi/actions/workflows/newsletter.yml)

- [최근 수집일과 상태](exports/latest.json) · [날짜별 목록](exports/index.json) · [실행 기록](https://github.com/DummyDale/apple_mi/actions/workflows/daily.yml)
- [공급사와 주요 제조 지역](reference/suppliers.csv) · [사업장 상세](reference/facilities.csv) · [추가 근거](reference/updates.csv) · [출처](config/sources.json)
- [분석 일보](reports/daily) · [이슈 이력](reports/events) · [작성 양식](reports/STYLE.md) · [운영 설명](docs/guide.md)

날짜 폴더의 review.md는 기계적으로 정렬한 기사 후보 목록이다. AI가 원문을 검토한 결과는 별도의 reports 폴더에서 확인한다. 분석 파일이 없으면 검토 완료로 간주하지 않는다.

공개자료만 사용한다. 비공개 업무 자료, 계정 정보, 유료 원문은 등록하지 않는다.

## 오프라인 열람

[검색 화면 사용법](viewer/README.md) · [최신 ZIP 내려받기](https://github.com/DummyDale/apple_mi/archive/refs/heads/main.zip)

승인된 환경에서 ZIP을 가져오면 HTML 검색 화면과 SQLite가 생성된다. 도구에 외부 업로드 기능은 없다.

정상일에는 수집한 원문만 검토한다. 직접 요청 후에도 수집되지 않거나 핵심 출처가 모두 실패한 경우에만 GPT가 같은 구간을 한 번 보완 검색한다. [휴일과 복구 기준](docs/newsletter.md) 참조.
