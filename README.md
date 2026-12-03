# 외화 지갑 QA 포트폴리오

외화 환전·결제 웹앱을 대상으로 요구사항 분석, 테스트 설계, 결함 보고, 자동화까지 진행한 프로젝트입니다.

![외화 지갑 화면](docs/images/app.png)

## 결과 (빌드 1.0.0)

테스트 케이스 14개를 자동화해 27가지 조건으로 실행했고, 결함 4건을 찾았습니다.

| 결함 | 심각도 |
|---|---|
| 실패한 결제가 거래내역에 남는다 | 높음 |
| 한도 최댓값으로 환전하면 거절된다 | 보통 |
| 통화를 바꿔도 예상 원화 금액이 바뀌지 않는다 | 보통 |
| 영어 화면에 한국어 오류 메시지가 표시된다 | 낮음 |

- [요구사항](docs/requirements.md)
- [테스트 케이스](docs/test-cases.md)
- [버그 리포트](docs/bug-reports.md)

## 테스트 방식

- 금액 계산과 거절 규칙은 빠르고 안정적인 API 테스트로, 사용 흐름과 다국어·모바일은 화면 테스트로 확인합니다.
- 테스트마다 잔액을 초기화해 실행 순서가 결과에 영향을 주지 않습니다.
- 보고한 결함은 `xfail`로 표시합니다. 결함이 수정되면 테스트가 실패로 바뀌어 표시를 지울 때를 알려줍니다.

## 실행 방법 (Windows, Python 3.13)

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
$env:PLAYWRIGHT_BROWSERS_PATH="$HOME\.playwright-browsers"
.\.venv\Scripts\python.exe -m playwright install chromium
.\.venv\Scripts\python.exe -m pytest
```

설치한 뒤에는 `테스트 실행.bat`을 더블클릭하면 전체 테스트를 실행하고 TC 번호별 결과를 엑셀로 보여줍니다. 테스트 케이스 문서에 있지만 자동화하지 않은 항목은 `미실행`으로 표시합니다.

앱을 직접 써 보려면 `.\.venv\Scripts\python.exe -m app.server`를 실행하고 http://127.0.0.1:5000 을 엽니다.

## 참고

앱은 연습용이며 결함을 일부러 넣었습니다. 실제 서비스나 돈과는 관련이 없습니다. 앱과 테스트 코드의 초안은 AI 도구(Claude)로 작성했습니다.
