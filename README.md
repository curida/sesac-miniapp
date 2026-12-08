# 제약영업 설계도우미

여러 의료기관을 담당하며 반복적으로 방문하는 제약 영업사원

미니 앱 스타터 템플릿으로 만든 공개 저장소입니다. 만드는 순서는 강의 사이트의 문서 "4일차 미니 프로젝트 1 가이드"와 "5일차 미니 프로젝트 1 가이드"에 있습니다. API 키는 `.env`(내 컴퓨터), GitHub Secrets(AI 코드 리뷰), Streamlit Secrets(배포한 앱, 5일차 전용 키)에만 둡니다.

## 공개 URL

(배포한 뒤 앱 주소를 적습니다)

## 파일 안내

| 시간 | 파일 또는 폴더 | 하는 일 |
|---|---|---|
| 4일차 오전 | `.env.example` | 키 이름만 적힌 본보기 파일입니다. 복사해 `.env` 를 만들고, 키는 `.env` 에만 적습니다. 이 파일의 키 값은 비워 둡니다 |
| 4일차 오전 | `AGENTS.md` | 맨 아래에 README 자동 기록 규칙을 붙입니다 |
| 4일차 오전 | `requirements.md` | 기획 정리, 요구사항 체크리스트, 테스트 입력 4개를 적습니다 |
| 4일차 오전, 오후 | `app.py` | Codex 에 요청해 핵심 기능 2개를 만들고, "바꿀 자리" 주석 세 곳을 내 주제에 맞게 바꿉니다 |
| 읽기만 | `solar.py` | Solar 를 호출하는 chat 함수입니다(2일차 노트북과 같음) |
| 읽기만 | `.github/workflows/ai-review.yml`, `.github/scripts/ai_review.py` | push 할 때마다 바뀐 .py 파일과 `requirements.md` 를 Solar 에 보내 AI 코드 리뷰 댓글을 답니다. 고치지 않습니다 |

## 제출할 내용

아래 칸을 내 말로 채웁니다. 12-07(월) 마감 점검 전에 채워 push 하고, 12-08(화)까지 보완합니다.

### 주요 기능

병의원을 HIRA 실시간 정보로 검색하고, 서비스가 응답하지 않을 때 공식 분기별 CSV로 이어서 검색합니다. 선택한 기관별 방문 일지와 방문 준비 보고서를 관리합니다.
방문 준비 보고서는 공개 정보와 과거 기록을 분석해 목표, 준비 자료, 예상 질문과 의료진 참고 정보를 정리합니다.
새 방문 일지에는 의료진 정보와 방문 목적·기록·제품 정보를 저장하고, 기존 보고서는 상세 확인·수정·삭제할 수 있습니다.
Google Sheets 공용 저장소를 설정하면 localhost와 Streamlit Cloud에서 같은 기록을 읽고 쓸 수 있습니다. 설정하지 않으면 각 실행 환경의 로컬 파일에 보존됩니다.

### 병의원 검색과 공용 저장소 설정

HIRA 실시간 검색이 실패하면 앱은 공공데이터포털의 [전국 병의원·약국 현황 파일](https://www.data.go.kr/data/15051059/fileData.do)에서 병원정보 CSV를 받아 검색합니다. CSV는 분기별 자료라 최신 변경이 늦게 반영될 수 있습니다. 같은 기관은 HIRA와 CSV의 기관 식별값으로 연결합니다. 파일은 실행 중 24시간 캐시합니다.

localhost와 배포 앱에서 같은 방문 자료를 쓰려면 다음과 같이 비공개 Google Sheets를 설정합니다.

1. Google Sheets에 비공개 스프레드시트를 만들고 첫 번째 탭 이름을 `Records`로 지정합니다. 처음에는 빈 시트여도 됩니다.
2. Google Cloud에서 서비스 계정을 만들고 Google Sheets API와 Google Drive API를 활성화합니다. 서비스 계정 이메일에 스프레드시트 편집 권한을 줍니다.
3. 서비스 계정 자격 증명과 스프레드시트 주소를 localhost의 `.streamlit/secrets.toml`과 Streamlit Cloud의 앱 설정 → Secrets에 각각 입력합니다. 파일이나 키는 GitHub에 올리지 않습니다.

```toml
[connections.gsheets]
spreadsheet = "스프레드시트 URL"
type = "service_account"
project_id = "서비스 계정 JSON의 project_id"
private_key_id = "서비스 계정 JSON의 private_key_id"
private_key = "서비스 계정 JSON의 private_key"
client_email = "서비스 계정 JSON의 client_email"
client_id = "서비스 계정 JSON의 client_id"
token_uri = "https://oauth2.googleapis.com/token"
```

로컬 앱을 이 설정으로 처음 실행하면 기존 `.local/app_data.json`의 병의원과 방문 기록을 시트에 병합합니다. 같은 설정을 배포 앱에도 넣으면 양쪽에서 같은 자료가 보입니다. 시트는 비공개로 유지하고 [Streamlit의 Google Sheets 연결 안내](https://docs.streamlit.io/develop/tutorials/databases/private-gsheet)를 따릅니다.

### 시스템 구조

```mermaid
flowchart LR
    U[사용자] --> UI[Streamlit 화면 app.py]
    UI --> DIR[hospital_directory.py HIRA 실시간·공식 CSV 검색]
    UI --> PREP[visit_preparation.py 프롬프트·기록 정리]
    UI --> F1[방문 준비 feature_1]
    UI --> F2[방문 일지 feature_2]
    F1 --> SOL[solar.py chat 함수]
    F2 --> SOL
    SOL --> API[Upstage Solar API]
    API --> SOL --> UI
    UI --> STORE[report_storage.py]
    STORE --> JSON[로컬 .local/app_data.json]
    STORE --> SHEET[설정 시 비공개 Google Sheets]
```

병의원 검색 결과는 `hospital_directory.py`가 HIRA 병원정보 API에서 가져오며, 실패하면 공식 CSV를 검색합니다. `app.py`가 입력값을 기능 함수에 전달하고, `visit_preparation.py`가 기관별 기록과 프롬프트를 준비합니다. `solar.py`의 `chat`이 Solar 응답을 돌려주면 화면에 표시하고, 보고서와 선택 기관은 `report_storage.py`를 통해 로컬 JSON 파일 또는 설정된 Google Sheets에 저장합니다.

### 핵심 AI 코드

방문 준비 기능의 시스템 프롬프트는 최근 기록과 제공된 근거를 우선하고, 기록에 없는 의료진 정보나 의학적 사실을 만들지 않도록 제한합니다.

```python
SYSTEM_PROMPT = (
    "너는 제약 영업사원의 의료기관 방문 준비를 돕는다. "
    "입력된 공개 정보와 선택한 의료기관의 이전 보고서만 근거로 사용한다. "
    "가장 최근 기록을 가장 크게 반영하고, 기록에 없는 사실이나 개인 정보를 추측하지 않는다. "
    "의료진 참고 정보는 항목별로 최신 유효 기재값을 사용하며, 값이 있는 항목은 생략하지 않는다. "
    "방문 준비 내용은 짧은 글머리표로 쓰고, 고객 정보와 의학적 준비 내용은 별도 구역으로 구분한다. "
    "공개 정보가 없으면 확인할 수 없다고 밝히며, 요청된 한국어 제목을 모두 포함해 작성한다. "
    "의약품의 효능·안전성·허가사항은 입력된 자료만 근거로 작성한다."
)

def feature_1(institution, public_info, reports, institution_key):
    user_prompt = build_feature1_prompt(
        institution, public_info, reports, institution_key=institution_key
    )
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user_prompt},
    ]
    result = chat(messages, model=MODEL, temperature=TEMPERATURE, max_tokens=MAX_TOKENS)
    report = result["choices"][0]["message"]["content"]
    doctor_profile = collected_doctor_profile(
        reports, institution_key or institution
    )
    return preserve_known_profile_sections(report, doctor_profile)
```

`feature_1`은 병원 공개 정보와 해당 기관의 과거 일지를 `build_feature1_prompt`로 묶어 Solar에 보냅니다. 응답을 받은 뒤 저장된 의료진 정보를 항목별로 보완해 결과를 화면과 방문 준비 보고서 목록에 전달합니다. 방문 일지 초안은 `feature_2`와 별도의 시스템 프롬프트를 사용합니다.

### 테스트 결과

`requirements.md` 의 테스트 입력 4개를 앱에 하나씩 넣고 확인할 점마다 예, 아니요를 적습니다.

| 번호 | 입력 | 확인할 점 | 결과(예, 아니요) |
|---|---|---|---|
| 1 | 핵심 기능 1: 가상종합병원 A의 과거 두 기록(가족 구성과 제품 자료 요청, 최근 허가사항 자료 요청), 기관 공개 정보 | 최근 요청을 우선 반영하고, 최신 기록에서 빈 가족 구성은 과거 기록으로 보완하며 기록에 없는 정보는 추측하지 않는가 | 예 — 방문 준비 보고서에 최신 허가사항 요청과 과거 가족 구성이 함께 반영되고 미기록 정보는 기록 없음으로 표시됨 |
| 2 | 핵심 기능 2: 가상의사 A, 추정 나이·관심사·방문 목적·방문 기록·제품 정보를 넣은 일반 일지 | 일지 저장 후 날짜·시간·목적이 목록에 보이고, 상세 화면에서 입력 내용이 확인되는가 | 예 — 저장 직후 목록 정렬과 표시를 확인하고, 두 번 눌러 의료진 참고 정보·방문 기록·제품 정보를 확인함 |
| 3 | 병의원을 선택하고 주요 방문 목적과 방문 기록을 비운 채 저장 | 안내가 표시되고 빈 보고서가 저장되지 않는가 | 예 — 한국어 입력 안내가 표시되고 목록 항목 수가 늘지 않음 |
| 4 | 가상병원 B를 선택하고 `다음 방문에 진료 자료 전달` 목적의 일지 1건 확인 | A의 기록이 섞이지 않고, B의 일지가 선택 강조와 상세 보기로 동작하는가 | 예 — B의 일지만 표시되고 옅은 붉은색 선택 상태와 두 번 누른 상세 보기를 확인함 |

### 자가 채점

`requirements.md` 의 요구사항 체크리스트를 앱에서 직접 눌러 보고 항목마다 예, 아니요로 확인합니다.

- 요구사항 체크리스트 10개 중 10개가 예입니다
- 안 된 항목: 없음

### AI 코드 리뷰로 고친 점

- 지적: AI 코드 리뷰는 보고서의 의료진 참고 정보 보완 과정에서 예상하지 못한 오류가 기능 실패 안내 범위 밖으로 빠질 수 있다고 지적했습니다.
- 고친 점: 보완 처리는 이미 `feature_1` 호출 안에서 실행되고 있음을 확인하고, `run_feature`에 일반 예외 처리와 한국어 안내를 추가해 예상하지 못한 오류도 화면에서 처리하도록 했습니다. 누락된 의료진 정보 복원 회귀 검증도 추가했습니다.
- 반영한 commit 메시지: `보고서 표시와 AI 응답 오류 처리를 보강했습니다`

## 제출 전 확인

마친 항목은 `[ ]` 안에 알파벳 `v` 를 적어 `[v]` 로 바꿉니다.

- [v] `requirements.md` 에 기획 정리, 요구사항 체크리스트, 테스트 입력 4개를 적었습니다
- [v] 핵심 기능 2개가 앱에서 동작합니다
- [v] 테스트 입력 4개의 결과를 "테스트 결과"에 적었습니다
- [v] 요구사항 체크리스트로 자가 채점해 몇 개 중 몇 개가 예인지와 안 된 항목을 적었습니다
- [v] AI 코드 리뷰의 지적 하나 이상을 반영하고 "AI 코드 리뷰로 고친 점"에 적었습니다
- [v] 주요 기능, 시스템 구조, 핵심 AI 코드를 적었습니다
- [v] 아래 "프롬프트와 수정 이력" 표에 기록이 쌓였습니다
- [v] 저장소에 API 키가 없습니다

## 프롬프트와 수정 이력

Codex 가 파일을 바꿀 때마다 아래 표에 한 줄씩 더합니다(AGENTS.md 의 README 자동 기록 규칙).

| 날짜 | 받은 요청 | 바꾼 파일 | 바꾼 내용 |
|---|---|---|---|
| 2026-12-07 | 기획에 맞춰 요구사항 체크리스트와 테스트 입력 4개 작성 | `requirements.md` | 제약 영업 방문 준비 기능의 확인 항목과 대표·빈·주제 외 입력 시나리오를 정리 |
| 2026-12-07 | 변경된 기획에 맞춰 요구사항 체크리스트와 테스트 입력 4개 수정 | `requirements.md` | 날짜·시간 기록, 보고서 검토·승인·저장, 최근 기록 우선 분석 흐름 반영 |
| 2026-12-07 | 핵심 기능 1 구현 | `app.py`, `visit_preparation.py`, `tests/test_visit_preparation.py` | 의료기관별 기록 분리와 최신순 분석, 방문 준비 프롬프트, 주제 외 입력 차단 구현 |
| 2026-12-07 | 병의원 검색과 일지 작성 화면 흐름 반영 | `app.py`, `hospital_directory.py`, `visit_preparation.py`, `requirements.md`, `tests/test_visit_preparation.py` | HIRA 병의원 검색, 선택·상세·수정 동작과 초안 검토·승인 저장 흐름 반영 |

| 2026-12-07 | GitHub에 README 수정 이력이 보이지 않는 원인 확인 및 반영 | README.md 및 미커밋 변경 파일 | 이력이 로컬 미커밋 상태였음을 확인하고 변경분을 원격 반영할 수 있도록 정리 |
| 2026-12-07 | GitHub에 README 수정 이력이 보이지 않는 원인 확인 및 반영 | `README.md` 및 미커밋 변경 파일 | 이력이 로컬 미커밋 상태였음을 확인하고 변경분을 원격 반영할 수 있도록 정리 |
| 2026-12-07 | AGENTS.md 수정 시 README 이력을 남기도록 규칙 추가 | `AGENTS.md`, `README.md` | 변경 요청별 이력 기록 규칙을 저장소에 반영하고 이 변경을 이력 표에 기록 |
| 2026-12-07 | 추가 공개 정보 안내와 방문 일지 입력 항목·버튼 배치 조정 | `app.py`, `visit_preparation.py` | 병원 공개 정보 입력 용도를 설명하고 의료진 정보 및 방문 기록 필드를 추가해 초안 생성에 반영 |
| 2026-12-07 | 방문 준비 보고서·일지 목록 저장과 수정·삭제 기능 반영 | `app.py`, `requirements.md` | 방문 준비 보고서를 목록에 저장하고 일지는 날짜·시간·목적과 함께 저장·열람·수정·삭제할 수 있도록 반영 |
| 2026-12-07 | 과거 방문 일지의 의료진 정보를 항목별로 누적하도록 보완 | `app.py`, `visit_preparation.py`, `requirements.md` | 최신 일지에 비어 있는 가족 구성 등은 과거의 명시 기록으로 채우고 기억 항목에 보존 |
| 2026-12-07 | 과거 의료진 정보 누락 방지와 새로고침 후 보고서 보존 | `app.py`, `visit_preparation.py`, `report_storage.py`, `requirements.md`, `.gitignore` | 과거 일지의 최신 기재값을 항목별로 합쳐 방문 준비 보고서에 보존하고 병원·보고서를 GitHub에서 제외되는 로컬 파일에 저장 |
| 2026-12-07 | 보고서 유형 탭·선택 강조·목록 구분선과 상세 카드 구성 | `app.py`, `requirements.md` | 방문 준비 보고서와 일지를 분리하고 더블클릭 상세 보기, 옅은 붉은색 선택 표시, 둥근 테두리와 행별 구분을 반영 |
| 2026-12-07 | 앱 재접속 후 방문 일지 유지를 위한 저장 흐름 수정 | `app.py`, `report_storage.py`, `requirements.md` | 세션 전체 덮어쓰기를 항목별 추가·수정·삭제 저장으로 바꾸고 마지막 병의원 선택과 기존 세션 자료 이관을 보완 |
| 2026-12-07 | 새로운 방문 일지 작성 폼이 열리지 않는 문제 수정 | `app.py` | 작성 폼을 보고서 수정 영역의 조건문 밖으로 옮겨 언제든 열리도록 하고 저장 처리를 폼 바깥으로 분리 |
| 2026-12-07 | 방문 일지 저장 시 함수 호출 오류 수정 | `app.py` | 저장 버튼 결과 변수명을 저장 함수와 분리해 버튼 클릭값이 함수 이름을 덮어쓰지 않도록 수정 |
| 2026-12-07 | 저장된 보고서의 방문 날짜 수정 기능 추가 | `app.py`, `requirements.md` | 보고서 수정 화면에 방문 날짜 입력을 추가하고 저장 시 변경된 날짜를 목록 및 로컬 저장소에 반영 |
| 2026-12-08 | 방문일지 날짜·시간 한 줄 수정과 의료진 정보 누락 방지 | `app.py`, `visit_preparation.py`, `requirements.md` | 수정 화면의 날짜·시간을 한 줄로 배치하고 보고서에 의사 이름·추정 나이 등 모든 의료진 정보를 항목별 최신 유효값으로 보존 |
| 2026-12-08 | 방문 준비 보고서의 픽토그램·핵심 항목 구성 개선 | `app.py`, `visit_preparation.py`, `requirements.md` | 방문 목표·준비 자료·예상 질문을 간결한 글머리표로 구성하고 요청 자료 표시, 구체적 준비 자료 설명, 의료진 고객 정보 분리 적용 |
| 2026-12-08 | 가족 정보와 준비 자료 표시 형식 세부 조정 | `app.py`, `visit_preparation.py`, `requirements.md` | 가족 구성에서 의료진 이름을 덧붙이지 않고, 고객 정보 하위 제목 간격·크기를 조절하며, 약품별 준비 자료 묶음과 이전 요청 표시 적용 |
| 2026-12-08 | 저장된 방문 준비 보고서의 가족 표기도 정리 | `app.py`, `visit_preparation.py` | 기존 보고서 열람 시 가족 구성 앞의 의료진 이름 포함 문구를 화면 표시에서 제거 |
| 2026-12-08 | 화면과 브라우저 탭 제목 변경 | `app.py` | 앱 제목과 페이지 제목을 `제약영업 설계도우미`로 통일 |
| 2026-12-08 | AI 보고서 후처리 오류 안내 보강 | `app.py`, `tests/test_visit_preparation.py` | Solar 응답 후 의료진 정보 보완도 기능 호출 오류 처리 범위에서 안내하고 누락 정보 복원 회귀 검증 추가 |
| 2026-12-08 | 테스트 중 상세 열기 지연 개선 | `visit_preparation.py`, `tests/test_visit_preparation.py` | Streamlit 재실행이 늦어도 같은 목록을 두 번 눌러 상세 내용을 열도록 허용 시간을 10초로 조정 |
| 2026-12-08 | 테스트 입력 4건 실행과 요구사항 자가 채점 | `visit_preparation.py`, `tests/test_visit_preparation.py` | 네 가지 시나리오의 앱 확인 결과와 체크리스트 10개 판정을 기록하고, 브라우저 재실행이 느린 경우에도 두 번 눌러 상세 보기가 동작하도록 보완 |
| 2026-12-08 | Solar 자동 판정 스크립트와 제출용 README 설명 추가 | `README.md`, `test_app.py`, `test_log.md` | 앱 기능 함수의 테스트 입력 3건과 Solar 판정 근거를 실행 시각별로 누적하고, 주요 기능·시스템 구조·핵심 AI 코드 설명을 작성 |
| 2026-12-08 | HIRA 검색 인증 형식 보정과 오류 안내 구체화 | `app.py`, `hospital_directory.py`, `tests/test_hospital_directory.py` | URL 인코딩 인증키를 요청 전에 정규화하고 HIRA 인증·이용 오류를 안전하고 실행 가능한 안내로 표시하며, 가짜 응답으로 파서와 키 전달 회귀 검증 추가 |
| 2026-12-08 | HIRA 미분류 응답 코드 진단 표시 | `hospital_directory.py`, `tests/test_hospital_directory.py` | 응답 본문이나 키는 노출하지 않고 미분류 HIRA 오류 코드만 화면에 표시해 권한·신청 상태 원인을 좁히도록 보완 |
| 2026-12-08 | 공공데이터포털 오류 코드별 처리와 안전한 진단 로그 추가 | `hospital_directory.py` | 공통 오류 코드와 병원정보서비스 인증 오류를 코드별 안내로 분류하고 UTC 시각·응답 코드·HTTP 상태를 기록하되 API 키·검색어·요청 주소는 로그에서 제외 |
| 2026-12-08 | 병의원 검색의 연결 실패 원인을 화면에 구체적으로 표시 | `app.py`, `hospital_directory.py` | 연결 시간 초과·DNS/TLS 연결 실패·리다이렉트·HTTP 거부를 구분해 안내하고 로그에 예외 유형 체인을 추가해 일반 연결 실패 문구만 보이던 문제를 개선 |
| 2026-12-08 | 미분류 HIRA 오류의 제공기관 상세 메시지 표시 | `hospital_directory.py` | 코드 99와 미분류 응답은 인증키·검색어를 가린 제공기관 원인 메시지를 화면에 함께 보여 서버 장애와 앱 설정 문제를 구분 |
| 2026-12-08 | 실행 중인 앱에 병의원 검색 진단 코드 재적용 | `app.py` | 병의원 검색 모듈을 앱 시작 시 다시 불러 로컬 Streamlit 실행 중에도 최신 진단 메시지와 오류 분류가 반영되도록 수정 |
| 2026-12-08 | HIRA 장애 시 CSV 검색과 로컬·배포 공용 저장소 연결 | `hospital_directory.py`, `app.py`, `report_storage.py`, `requirements.md`, `pyproject.toml`, `uv.lock` | 공식 병원 CSV 검색 대체 경로를 추가하고, Google Sheets를 설정하면 로컬 기존 기록을 병합해 Streamlit Cloud와 같은 병원·일지를 공유 |
| 2026-12-08 | 배포 환경의 모듈 재로딩 ImportError 수정 | `app.py` | Streamlit 시작 시 `importlib.reload`를 호출하지 않고 Python의 일반 모듈 import를 사용하도록 바꿔 배포 시 ImportError를 제거 |
