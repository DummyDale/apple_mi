# Apple MI 아침 메일

한국시간 02:00 본수집, 06:00 증분 수집, 07:00 원문 대조 및 분석, 08:00 발송 목표. 02:17·06:17에는 GitHub가 누락을 보완하며 예약 지연 가능. 기존 로컬 수집자료 형식 유지. 외부에는 공개정보만 저장.

## 최초 설정

[Actions Secrets](https://github.com/DummyDale/apple_mi/settings/secrets/actions)에서 저장소별로 등록. 메일 주소나 비밀번호를 코드·이슈에 입력하지 않는다.

| 이름 | 용도 |
|---|---|
| GMAIL_ADDRESS | 발신 Gmail 계정 |
| GMAIL_APP_PASSWORD | 이 발송용 Google 앱 비밀번호 |
| APPLE_MI_TEST_RECIPIENT | 테스트 주소 한 개 |
| APPLE_MI_RECIPIENT | 정식 수신 주소 한 개. 등록 시 정식 자동 발송 가능 |

1. 먼저 위 세 항목 등록. [Apple MI newsletter](https://github.com/DummyDale/apple_mi/actions/workflows/newsletter.yml) → Run workflow → main → test 선택. 첫 시험에 2026-12-14 사용 가능.
2. 메일 제목의 [TEST], 한글 표시, 분석 일보 MD 첨부와 ZIP 링크 확인. test는 실제 수신자 주소로 대체하지 않음.
3. 회사의 자료 반입 및 메일 정책에 맞는 경우 APPLE_MI_RECIPIENT 등록. 정식 발송 중단은 이 값 삭제. 주소는 하나만 허용.
4. preview는 발송 없이 mail-archive 브랜치의 previews 폴더에 HTML 저장. 실행 로그에 경로 표시. send는 날짜를 비우고 한국시간 08시부터 정오 전까지 당일분만 처리.

## 주소 확인

[Apple MI address check](https://github.com/DummyDale/apple_mi/actions/workflows/mail-address-check.yml)의 Run workflow에서 main 선택. 발신·테스트·정식 주소의 형식만 검사하며 Gmail 로그인과 발송은 하지 않음. 각 Secret의 값에는 이메일 주소 한 개만 입력. 이름, 따옴표, 쉼표, 세미콜론, 추가 주소 제외. 주소 검사에서는 세 설정을 모두 확인하며 실제 test 실행에는 발신·테스트 주소만 사용.

## 동작 및 복구

- 수집 요청 파일 config/initial-run.txt에는 한국 날짜 및 선택적인 회차 표시만 기록. 당일 발행한 일보가 있으면 자동 재수집 금지. 두 차례 수집은 기사 ID와 버전으로 중복 제거.
- 분석 일보는 reports/daily 아래 날짜별 MD. 첫 줄에 핵심 판단. 이어서 ‘### 부품 수요와 대응’ 아래에 근거가 있는 ‘- 예상 영향 — …’과 ‘- 점검 포인트 — …’를 기재. 메일 상단의 ‘당사 관점’에는 공개정보 기반 분석만 표시. 과거 양식은 첫 번째 영향 문장을 상단에 한 번만 표시. 구역은 ### 제목, 기사별 **제목**, 이어서 '- 사실 — …', '- 영향 — …'에 등급과 개별 HTTPS 원문 기재. 마지막 ### 수집 현황에 당일 exports/latest.json의 batch 16자리 명시. 새 이슈가 없으면 '특이사항 없음' 기재. 이전 일보·분석 전 목록·해시 불일치·수집 실패 시 메일 중단.
- 발송 요청은 config/mail-request.txt의 당일 날짜 한 줄로 처리. 09:00 복구 요청은 날짜 뒤에 retry 추가. 예약 실행은 08:17·09:17에도 보완. 08시 전 발송 금지. 07:50 이후 조기 요청은 08시까지 대기.
- 정식 메일은 GitHub Issue와 같은 최신 확정 일보를 사용. 날짜와 배치 및 Issue 게시를 확인. 원본 MD는 그대로 첨부. 당일 ZIP은 mail-archive의 daily 아래에 공개용 데이터와 분석 프롬프트만 포함. ZIP 저장 실패 시 MD·전체 ZIP 유지. 비공개 GitHub 로그인 필요.
- mail-archive의 delivery/YYYY-MM-DD.claim은 SMTP 제출 직전 생성, .sent는 서버 접수 직후 생성. .sent가 있으면 재발송 금지. .claim만 있으면 Gmail 보낸편지함 확인 전까지 재시도 금지. 미발송을 확인한 경우에만 해당 날짜 .claim을 별도로 정리한 뒤 send 실행. 인증 전 연결 실패만 한 번 자동 재시도. SMTP 접수와 실제 수신은 별도 확인.
- 자료가 늦거나 Secret 누락 시 발송을 보류. Actions 실행 로그에서 원인 확인. 수집 재실행으로 배치가 바뀌면 같은 날짜의 새 판본(-v2.md 등)에 최신 배치를 넣어 재검토. 당일 이미 수신한 메일은 자동으로 재발송하지 않음.
