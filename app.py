# 미니 앱: Streamlit 화면 하나에 Solar 호출을 이은 앱입니다.
# 실행: uv run streamlit run app.py
# "바꿀 자리" 주석 세 곳을 내 주제에 맞게 바꿉니다.
import importlib
import os
import time
import uuid
from datetime import datetime

import requests
import streamlit as st
from dotenv import load_dotenv

import hospital_directory

hospital_directory = importlib.reload(hospital_directory)
from hospital_directory import HospitalDirectoryError, search_hospitals_with_fallback
import report_storage

report_storage = importlib.reload(report_storage)
from report_storage import (
    SharedStorageError,
    delete_visit_report,
    load_app_data,
    migrate_missing_data,
    save_hospital,
    save_selected_hospital,
    save_visit_report,
    using_google_sheets,
)
from solar import chat
import visit_preparation

visit_preparation = importlib.reload(visit_preparation)
from visit_preparation import (
    build_feature1_prompt,
    build_feature2_prompt,
    collected_doctor_profile,
    preserve_known_profile_sections,
    remove_clinician_prefix_from_family,
    reports_for_institution,
    resolve_report_click,
)

# 바꿀 자리: SYSTEM_PROMPT 와 생성 파라미터
SYSTEM_PROMPT = (
    "너는 제약 영업사원의 의료기관 방문 준비를 돕는다. "
    "입력된 공개 정보와 선택한 의료기관의 이전 보고서만 근거로 사용한다. "
    "가장 최근 기록을 가장 크게 반영하고, 기록에 없는 사실이나 개인 정보를 추측하지 않는다. "
    "의료진 참고 정보는 항목별로 최신 유효 기재값을 사용하며, 값이 있는 항목은 생략하지 않는다. "
    "방문 준비 내용은 짧은 글머리표로 쓰고, 고객 정보와 의학적 준비 내용은 별도 구역으로 구분한다. "
    "공개 정보가 없으면 확인할 수 없다고 밝히며, 요청된 한국어 제목을 모두 포함해 작성한다. "
    "의약품의 효능·안전성·허가사항은 입력된 자료만 근거로 작성한다."
)
FEATURE2_SYSTEM_PROMPT = (
    "너는 제약 영업 상담 기록을 정리해 방문 보고서 초안을 작성한다. "
    "상담 핵심, 요청사항, 후속 조치를 분리하고 입력된 제품 정보만 반영한다. "
    "효능·안전성·허가사항·임상 근거와 기록에 없는 개인 정보를 지어내지 않는다. "
    "자료가 부족한 항목은 확인이 필요하다고 쓰고 한국어로 답한다."
)
REVISION_SYSTEM_PROMPT = (
    "너는 제약 영업 방문 보고서의 수정 도우미다. 기존 초안과 사용자의 수정 요청을 반영해 "
    "전체 보고서를 다시 작성한다. 제공된 내용에 없는 사실이나 제품 주장을 지어내지 않고 "
    "한국어로 답한다. 결과는 다시 검토할 초안이다."
)
MODEL = "solar-mini-4-5"
TEMPERATURE = 0.3  # 낮을수록 같은 입력에 비슷한 답이 나옵니다
MAX_TOKENS = 3000  # 보고서 답 길이의 상한(토큰 수)

KEY_HELP = ".env 파일에 UPSTAGE_API_KEY=키 한 줄을 적고 저장합니다. 배포한 앱은 Streamlit Secrets 에 같은 이름으로 넣습니다."


# 바꿀 자리: 기능 함수 두 자리. 기능 1 은 예시입니다. 기능 2 는 같은 모양으로 이 아래에 만듭니다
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


def feature_2(
    institution,
    report_date,
    report_time,
    doctor_profile,
    consultation_note,
    product_info,
):
    user_prompt = build_feature2_prompt(
        institution,
        report_date,
        report_time,
        consultation_note,
        product_info,
        doctor_profile=doctor_profile,
    )
    messages = [
        {"role": "system", "content": FEATURE2_SYSTEM_PROMPT},
        {"role": "user", "content": user_prompt},
    ]
    result = chat(messages, model=MODEL, temperature=TEMPERATURE, max_tokens=MAX_TOKENS)
    return result["choices"][0]["message"]["content"]


def revise_report(report_content, revision_request):
    messages = [
        {"role": "system", "content": REVISION_SYSTEM_PROMPT},
        {
            "role": "user",
            "content": f"기존 보고서 초안:\n{report_content}\n\n사용자의 수정 요청:\n{revision_request}",
        },
    ]
    result = chat(messages, model=MODEL, temperature=TEMPERATURE, max_tokens=MAX_TOKENS)
    return result["choices"][0]["message"]["content"]


def error_text(error):
    # 호출 실패를 상태 코드별 한글 안내로 바꿉니다
    if isinstance(error, requests.HTTPError):
        code = error.response.status_code
        if code == 401:
            return "키가 맞지 않습니다(401). .env 의 UPSTAGE_API_KEY 를 확인합니다. 배포한 앱은 Streamlit Secrets 를 확인합니다."
        if code == 403:
            return "이 키로는 호출할 수 없습니다(403). Upstage Console 에서 크레딧을 확인합니다."
        if code == 429:
            return "요청이 많아 잠시 막혔습니다(429). 잠시 뒤 다시 누릅니다."
        return f"Solar 가 답하지 못했습니다(상태 코드 {code}). 잠시 뒤 다시 누릅니다."
    return "Solar 에 연결하지 못했습니다. 인터넷 연결을 확인하고 다시 누릅니다."


def persist_data(action, *values):
    """저장 오류를 Streamlit의 일반 오류 화면 대신 한국어 안내로 표시합니다."""
    try:
        action(*values)
        return True
    except SharedStorageError as error:
        st.error(str(error))
        return False


def run_feature(feature, *inputs):
    # 키를 확인하고 기능 함수를 호출합니다. 실패하면 한글 안내를 보이고 None 을 돌려줍니다
    # inputs 에는 기능 함수에 넘길 입력이 차례로 들어갑니다(예: run_feature(feature_1, text))
    if not os.getenv("UPSTAGE_API_KEY"):
        st.warning("API 키가 없어 호출하지 않았습니다. " + KEY_HELP)
        return None
    try:
        with st.spinner("Solar 가 답을 쓰고 있습니다"):
            return feature(*inputs)
    except (KeyError, IndexError, ValueError):  # 답이 예상과 다른 모양일 때
        st.error("Solar 가 예상과 다른 응답을 돌려줬습니다. 잠시 뒤 다시 누릅니다.")
    except requests.RequestException as error:
        st.error(error_text(error))
    except Exception:
        st.error("기능 처리 중 예상하지 못한 오류가 발생했습니다. 잠시 뒤 다시 시도합니다.")
    return None


load_dotenv(".env", override=True)  # 화면을 다시 그릴 때마다 .env 를 다시 읽습니다

# 바꿀 자리: 화면 글(탭 제목, 제목, 설명, 입력 칸 이름, 버튼 글자, 안내 문장)
st.set_page_config(page_title="제약영업 설계도우미")
st.markdown(
    """
    <style>
    div[data-testid="stVerticalBlockBorderWrapper"] {
        border-radius: 12px;
    }
    .st-key-report_tabs div[role="radiogroup"] {
        gap: 0.5rem;
        border-bottom: 1px solid rgba(49, 51, 63, 0.2);
    }
    .st-key-report_tabs div[role="radiogroup"] > label {
        border: 1px solid rgba(49, 51, 63, 0.18);
        border-radius: 8px 8px 0 0;
        padding: 0.45rem 1rem;
        margin-bottom: -1px;
        background: rgba(255, 255, 255, 0.8);
    }
    .st-key-report_tabs div[role="radiogroup"] > label > div:first-child {
        display: none;
    }
    .st-key-report_tabs div[role="radiogroup"] > label:has(input:checked) {
        background: rgba(255, 75, 75, 0.12);
        border-color: rgba(255, 75, 75, 0.38);
        border-bottom: 2px solid #ff4b4b;
        font-weight: 600;
    }
    </style>
    """,
    unsafe_allow_html=True,
)
st.title("제약영업 설계도우미")
st.write("병의원을 검색하고 상담 보고서를 관리해 다음 방문을 준비합니다.")
if not os.getenv("UPSTAGE_API_KEY"):
    st.warning("API 키가 없습니다. " + KEY_HELP)

try:
    stored_data = load_app_data()
except SharedStorageError as error:
    st.error(str(error))
    st.stop()
if using_google_sheets():
    st.caption("저장소: 비공개 Google Sheets 공용 저장소")
else:
    st.info("현재 저장소는 이 실행 환경의 로컬 파일입니다. localhost와 Streamlit Cloud 간 동기화에는 양쪽에 같은 Google Sheets 비밀 설정이 필요합니다.")
st.session_state.setdefault("hospitals", stored_data["hospitals"])
st.session_state.setdefault("visit_reports", stored_data["visit_reports"])
for hospital_id, hospital in stored_data["hospitals"].items():
    st.session_state["hospitals"].setdefault(hospital_id, hospital)
known_report_ids = {report.get("id") for report in st.session_state["visit_reports"]}
st.session_state["visit_reports"].extend(
    report
    for report in stored_data["visit_reports"]
    if report.get("id") not in known_report_ids
)
st.session_state.setdefault("hospital_search_results", [])
default_hospital_id = stored_data["selected_hospital_id"]
if not default_hospital_id and len(stored_data["hospitals"]) == 1:
    default_hospital_id = next(iter(stored_data["hospitals"]))
st.session_state.setdefault("selected_hospital_id", default_hospital_id)
st.session_state.setdefault("selected_report_id", None)
st.session_state.setdefault("open_report_id", None)
st.session_state.setdefault("last_clicked_report_id", None)
st.session_state.setdefault("last_clicked_report_at", None)
st.session_state.setdefault("edit_report_id", None)
st.session_state.setdefault("writer_hospital_id", None)
st.session_state.setdefault("draft_reports", {})
st.session_state.setdefault("visit_prep_results", {})
if not st.session_state["selected_hospital_id"] and len(st.session_state["hospitals"]) == 1:
    st.session_state["selected_hospital_id"] = next(
        iter(st.session_state["hospitals"])
    )

for saved_report in st.session_state["visit_reports"]:
    saved_report.setdefault("id", uuid.uuid4().hex)
if not st.session_state.get("_local_store_migration_done"):
    migrate_missing_data(
        st.session_state["hospitals"],
        st.session_state["visit_reports"],
        st.session_state["selected_hospital_id"],
    )
    st.session_state["_local_store_migration_done"] = True

selected_hospital_id = st.session_state["selected_hospital_id"]
selected_hospital = st.session_state["hospitals"].get(selected_hospital_id)
prep_results = st.session_state["visit_prep_results"]

with st.container(border=True):
    with st.form("hospital_search_form"):
        hospital_query = st.text_input("병의원 이름 검색")
        search_submitted = st.form_submit_button("병의원 검색")
    if not os.getenv("HIRA_SERVICE_KEY"):
        st.caption("실시간 검색 인증 정보가 없으면 HIRA 분기별 CSV 목록에서 검색합니다.")

if search_submitted:
    query = hospital_query.strip()
    if not query:
        st.info("검색할 병의원 이름을 입력합니다.")
    else:
        try:
            with st.spinner("병의원 정보를 조회하고 있습니다. CSV 첫 검색은 파일을 내려받아 잠시 더 걸릴 수 있습니다."):
                search_results, search_source = search_hospitals_with_fallback(
                    query, os.getenv("HIRA_SERVICE_KEY")
                )
            found_ids = {hospital["id"] for hospital in search_results}
            for hospital in st.session_state["hospitals"].values():
                if query.casefold() in hospital["name"].casefold() and hospital["id"] not in found_ids:
                    search_results.append(hospital)
                    found_ids.add(hospital["id"])
            st.session_state["hospital_search_results"] = search_results
            if "오류:" in search_source:
                st.warning(search_source)
            else:
                st.caption(search_source)
            if not search_results:
                st.info("검색 결과가 없습니다.")
        except HospitalDirectoryError as error:
            manual_results = [
                hospital
                for hospital in st.session_state["hospitals"].values()
                if query.casefold() in hospital["name"].casefold()
            ]
            st.session_state["hospital_search_results"] = manual_results
            if manual_results:
                st.warning(f"HIRA 및 CSV 검색이 실패했습니다: {error} 저장된 병의원 목록을 대신 표시합니다.")
            else:
                st.error(str(error))
        except ValueError:
            st.error("병의원 검색 결과를 읽지 못했습니다. HIRA 응답과 요청 조건을 확인합니다.")
            st.session_state["hospital_search_results"] = []

with st.expander("병의원 직접 등록"):
    with st.form("manual_hospital_form"):
        manual_name = st.text_input("병의원 이름")
        manual_address = st.text_input("공개 주소 (선택)")
        manual_public_info = st.text_area("확인된 공개 정보 (선택)")
        manual_submitted = st.form_submit_button("병의원 등록")

if manual_submitted:
    if not manual_name.strip():
        st.info("병의원 이름을 입력합니다.")
    else:
        hospital_id = "manual:" + uuid.uuid4().hex
        hospital = {
            "id": hospital_id,
            "name": manual_name.strip(),
            "address": manual_address.strip(),
            "public_info": "\n".join(
                value
                for value in (
                    f"직접 등록한 병의원 공개 주소: {manual_address.strip()}"
                    if manual_address.strip()
                    else "",
                    manual_public_info.strip(),
                )
                if value
            ),
        }
        st.session_state["hospitals"][hospital_id] = hospital
        st.session_state["hospital_search_results"] = [hospital]
        persist_data(save_hospital, hospital)
        st.success("병의원을 등록했습니다. 아래 이름 버튼을 눌러 선택합니다.")

search_results = st.session_state["hospital_search_results"]
if search_results:
    with st.container(border=True):
        st.subheader("병의원 검색 결과")
        for hospital in search_results:
            with st.container(border=True):
                columns = st.columns([3, 5])
                with columns[0]:
                    if st.button(
                        hospital["name"],
                        key=f"select_hospital_{hospital['id']}",
                        use_container_width=True,
                    ):
                        hospital = {
                            **hospital,
                            "public_info": hospital.get("public_info")
                            or "\n".join(
                                value
                                for value in (
                                    f"건강보험심사평가원 병원정보서비스 조회 기관명: {hospital['name']}",
                                    f"공개 주소: {hospital['address']}" if hospital.get("address") else "",
                                )
                                if value
                            ),
                        }
                        st.session_state["hospitals"][hospital["id"]] = hospital
                        st.session_state["selected_hospital_id"] = hospital["id"]
                        st.session_state["selected_report_id"] = None
                        st.session_state["open_report_id"] = None
                        st.session_state["last_clicked_report_id"] = None
                        st.session_state["last_clicked_report_at"] = None
                        st.session_state["edit_report_id"] = None
                        selected_hospital_id = hospital["id"]
                        selected_hospital = hospital
                        if persist_data(save_hospital, hospital):
                            persist_data(save_selected_hospital, hospital["id"])
                with columns[1]:
                    if hospital.get("address"):
                        st.caption(hospital["address"])

selected_hospital_id = st.session_state["selected_hospital_id"]
selected_hospital = st.session_state["hospitals"].get(selected_hospital_id)
if selected_hospital is None:
    st.info("병의원 검색 결과에서 병의원 이름을 눌러 선택합니다.")
else:
    with st.container(border=True):
        st.markdown(f"### {selected_hospital['name']}")
        if selected_hospital.get("address"):
            st.caption(f"주소: {selected_hospital['address']}")
        if selected_hospital.get("public_info"):
            st.caption("병의원 정보 출처: 건강보험심사평가원 병원정보서비스 또는 직접 등록")

        st.text_area(
            "추가 공개 정보 (선택)",
            help="병의원 웹사이트·공식 자료 등에서 확인한 진료 분야, 기관 소개 같은 공개 정보를 적습니다. 방문 준비 보고서 생성 때 병원 정보와 함께 참고합니다. 입력 내용은 현재 앱 세션에서 선택한 병의원에 연결됩니다.",
            key=f"public_info_{selected_hospital_id}",
        )

        if st.button("방문 준비 보고서 생성", type="primary", key="generate_visit_prep"):
            hospital_reports = reports_for_institution(
                st.session_state["visit_reports"], selected_hospital_id
            )
            additional_info = st.session_state.get(
                f"public_info_{selected_hospital_id}", ""
            )
            public_info = "\n".join(
                value
                for value in (selected_hospital.get("public_info", ""), additional_info)
                if value and value.strip()
            )
            if not public_info.strip() and not hospital_reports:
                st.info("공개 정보 또는 이전 보고서를 먼저 등록합니다. Solar 는 호출하지 않습니다.")
            else:
                answer = run_feature(
                    feature_1,
                    selected_hospital["name"],
                    public_info,
                    st.session_state["visit_reports"],
                    selected_hospital_id,
                )
                if answer:
                    now = datetime.now()
                    report_id = uuid.uuid4().hex
                    st.session_state["visit_reports"].append(
                        {
                            "id": report_id,
                            "institution": selected_hospital_id,
                            "institution_name": selected_hospital["name"],
                            "date": now.date().isoformat(),
                            "time": now.strftime("%H:%M"),
                            "visit_purpose": "방문 준비 보고서",
                            "report_type": "방문 준비",
                            "content": answer,
                        }
                    )
                    st.session_state["selected_report_id"] = report_id
                    st.session_state["open_report_id"] = None
                    st.session_state["saved_report_notice"] = "방문 준비 보고서를 목록에 저장했습니다."
                    if persist_data(save_visit_report, st.session_state["visit_reports"][-1]):
                        st.rerun()

    toolbar = st.columns([1, 2, 2, 1])
    with toolbar[1]:
        if st.button("선택한 보고서 수정", key="edit_selected_report", use_container_width=True):
            if st.session_state["selected_report_id"]:
                st.session_state["edit_report_id"] = st.session_state["selected_report_id"]
            else:
                st.info("먼저 목록에서 수정할 보고서를 누릅니다.")
    with toolbar[2]:
        if st.button("선택한 보고서 삭제", key="delete_selected_report", use_container_width=True):
            selected_id = st.session_state["selected_report_id"]
            if selected_id:
                st.session_state["visit_reports"] = [
                    report
                    for report in st.session_state["visit_reports"]
                    if report.get("id") != selected_id
                ]
                st.session_state["selected_report_id"] = None
                st.session_state["open_report_id"] = None
                st.session_state["edit_report_id"] = None
                st.session_state["saved_report_notice"] = "보고서를 삭제했습니다."
                if persist_data(delete_visit_report, selected_id):
                    st.rerun()
            else:
                st.info("먼저 목록에서 삭제할 보고서를 누릅니다.")
    hospital_reports = reports_for_institution(
        st.session_state["visit_reports"], selected_hospital_id
    )
    report_view = st.radio(
        "보고서 종류",
        ["방문 준비 보고서", "방문 일지"],
        horizontal=True,
        label_visibility="collapsed",
        key="report_tabs",
    )
    visible_reports = [
        report
        for report in hospital_reports
        if (report.get("report_type") == "방문 준비")
        == (report_view == "방문 준비 보고서")
    ]

    if report_view == "방문 일지":
        with st.container(border=True):
            st.caption("방문 일지와 방문 준비 보고서는 선택한 저장소에 보관됩니다. Google Sheets를 설정하면 localhost와 배포 앱이 같은 자료를 사용합니다.")
            if st.button("새로운 방문 일지 작성", key="write_new_report", use_container_width=True):
                st.session_state["writer_hospital_id"] = selected_hospital_id

    with st.container(border=True):
        st.subheader(report_view)
        if not visible_reports:
            empty_message = (
                "저장된 방문 준비 보고서가 없습니다."
                if report_view == "방문 준비 보고서"
                else "저장된 방문 일지가 없습니다. 작성 버튼으로 새 일지를 시작합니다."
            )
            st.info(empty_message)
        else:
            st.caption("목록 항목을 두 번 눌러 보고서 내용을 엽니다.")
            for report in visible_reports:
                selected = report["id"] == st.session_state["selected_report_id"]
                row_key = f"report_row_{report['id']}"
                if selected:
                    st.markdown(
                        f"""
                        <style>
                        div[data-testid="stVerticalBlockBorderWrapper"]:has(.st-key-{row_key}),
                        .st-key-{row_key} {{
                            background: rgba(255, 75, 75, 0.14) !important;
                            border-color: rgba(255, 75, 75, 0.42) !important;
                            border-radius: 10px !important;
                        }}
                        .st-key-{row_key} button {{
                            background: transparent !important;
                            border-color: transparent !important;
                        }}
                        </style>
                        """,
                        unsafe_allow_html=True,
                    )
                with st.container(key=row_key, border=True):
                    purpose = report.get("visit_purpose") or (
                        report.get("content", "").splitlines() or ["보고서"]
                    )[0]
                    label = f"{report['date']} {report['time']} · {purpose[:70]}"
                    if st.button(
                        label,
                        key=f"select_report_{report['id']}",
                        use_container_width=True,
                    ):
                        click_result = resolve_report_click(
                            selected_id=st.session_state["selected_report_id"],
                            last_clicked_id=st.session_state["last_clicked_report_id"],
                            last_clicked_at=st.session_state["last_clicked_report_at"],
                            clicked_id=report["id"],
                            now=time.monotonic(),
                        )
                        st.session_state["selected_report_id"] = click_result["selected_id"]
                        st.session_state["open_report_id"] = click_result["open_id"]
                        st.session_state["last_clicked_report_id"] = click_result["last_clicked_id"]
                        st.session_state["last_clicked_report_at"] = click_result["last_clicked_at"]
                        st.session_state["edit_report_id"] = None

    open_report = next(
        (
            report
            for report in hospital_reports
            if report["id"] == st.session_state["open_report_id"]
        ),
        None,
    )
    if open_report:
        st.markdown('<div style="height: 1rem"></div>', unsafe_allow_html=True)
        report_content = open_report["content"]
        if open_report.get("report_type") == "방문 준비":
            current_profile = collected_doctor_profile(
                st.session_state["visit_reports"], selected_hospital_id
            )
            report_content = remove_clinician_prefix_from_family(
                report_content, current_profile.get("의사 이름", "")
            )
        st.markdown(
            """
            <style>
            .st-key-open_report_content h4 {
                font-size: calc(1rem + 4px) !important;
                line-height: 1.25 !important;
                margin-top: 0.2rem !important;
                margin-bottom: 0 !important;
            }
            .st-key-open_report_content h4 + p,
            .st-key-open_report_content h4 + ul {
                margin-top: 0 !important;
            }
            .st-key-open_report_content p {
                margin-top: 0 !important;
                margin-bottom: 0.1rem !important;
            }
            </style>
            """,
            unsafe_allow_html=True,
        )
        with st.container(key="open_report_content", border=True):
            st.markdown("### 보고서 내용")
            st.markdown(report_content)

    edit_report = next(
        (
            report
            for report in hospital_reports
            if report["id"] == st.session_state["edit_report_id"]
        ),
        None,
    )
    if edit_report:
        with st.container(border=True):
            with st.form(f"edit_report_form_{edit_report['id']}"):
                edit_datetime_columns = st.columns(2)
                with edit_datetime_columns[0]:
                    edited_date = st.date_input(
                        "방문 날짜",
                        value=datetime.fromisoformat(edit_report["date"]).date(),
                        key=f"edit_report_date_{edit_report['id']}",
                    )
                with edit_datetime_columns[1]:
                    stored_time = (edit_report.get("time") or "00:00")[:5]
                    edited_time = st.time_input(
                        "방문 시간",
                        value=datetime.strptime(stored_time, "%H:%M").time(),
                        key=f"edit_report_time_{edit_report['id']}",
                    )
                edited_purpose = st.text_input(
                    "목록에 표시할 주요 방문 목적",
                    value=edit_report.get("visit_purpose", ""),
                    key=f"edit_report_purpose_{edit_report['id']}",
                )
                edited_content = st.text_area(
                    "보고서 수정",
                    value=edit_report["content"],
                    key=f"edit_report_content_{edit_report['id']}",
                    height=260,
                )
                save_edit = st.form_submit_button("수정 내용 저장")
            if save_edit:
                if not edited_content.strip():
                    st.info("보고서 내용을 비워 둘 수 없습니다.")
                else:
                    edit_report["date"] = edited_date.isoformat()
                    edit_report["time"] = edited_time.strftime("%H:%M")
                    edit_report["content"] = edited_content.strip()
                    edit_report["visit_purpose"] = edited_purpose.strip() or "방문 목적 미입력"
                    st.session_state["edit_report_id"] = None
                    st.session_state["saved_report_notice"] = "보고서를 수정했습니다."
                    if persist_data(save_visit_report, edit_report):
                        st.rerun()

    writer_open = st.session_state["writer_hospital_id"] == selected_hospital_id
    if writer_open:
        with st.container(border=True):
            st.markdown("#### 새로운 방문 일지 작성")
            with st.form(f"new_report_form_{selected_hospital_id}"):
                doctor_columns = st.columns(2)
                with doctor_columns[0]:
                    doctor_name = st.text_input(
                        "의사 이름", key=f"doctor_name_{selected_hospital_id}"
                    )
                with doctor_columns[1]:
                    doctor_age = st.text_input(
                        "나이(추정)", key=f"doctor_age_{selected_hospital_id}"
                    )

                personal_columns = st.columns(2)
                with personal_columns[0]:
                    family_composition = st.text_input(
                        "가족 구성", key=f"family_composition_{selected_hospital_id}"
                    )
                with personal_columns[1]:
                    interests = st.text_input(
                        "관심사/취미", key=f"interests_{selected_hospital_id}"
                    )

                personality = st.text_input(
                    "성격", key=f"personality_{selected_hospital_id}"
                )
                prescribing_tendency = st.text_input(
                    "처방 성향", key=f"prescribing_tendency_{selected_hospital_id}"
                )
                special_notes = st.text_input(
                    "특이사항", key=f"special_notes_{selected_hospital_id}"
                )
                visit_purpose = st.text_input(
                    "주요 방문 목적", key=f"visit_purpose_{selected_hospital_id}"
                )

                visit_datetime_columns = st.columns(2)
                with visit_datetime_columns[0]:
                    report_date = st.date_input(
                        "방문 날짜",
                        value=datetime.now().date(),
                        key=f"new_report_date_{selected_hospital_id}",
                    )
                with visit_datetime_columns[1]:
                    report_time = st.time_input(
                        "방문 시간",
                        value=datetime.now().time().replace(second=0, microsecond=0),
                        key=f"new_report_time_{selected_hospital_id}",
                    )

                consultation_note = st.text_area(
                    "방문 기록",
                    key=f"new_report_note_{selected_hospital_id}",
                    height=300,
                )
                product_info = st.text_area(
                    "제품 정보", key=f"new_report_product_{selected_hospital_id}"
                )
                report_save_submitted = st.form_submit_button("일지 저장")

            if report_save_submitted:
                if not visit_purpose.strip():
                    st.info("목록에서 확인할 수 있도록 주요 방문 목적을 입력합니다.")
                elif not consultation_note.strip():
                    st.info("방문 기록을 입력합니다.")
                else:
                    doctor_profile = {
                        "의사 이름": doctor_name.strip(),
                        "나이(추정)": doctor_age.strip(),
                        "가족 구성": family_composition.strip(),
                        "관심사/취미": interests.strip(),
                        "성격": personality.strip(),
                        "처방 성향": prescribing_tendency.strip(),
                        "특이사항": special_notes.strip(),
                    }
                    profile_section = "\n".join(
                        f"- {label}: {value}"
                        for label, value in doctor_profile.items()
                        if value
                    ) or "입력된 의료진 정보가 없습니다."
                    content = (
                        f"## 의료진 참고 정보\n{profile_section}\n\n"
                        f"## 주요 방문 목적\n{visit_purpose.strip()}\n\n"
                        f"## 방문 기록\n{consultation_note.strip()}\n\n"
                        f"## 제품 정보\n{product_info.strip() or '입력된 제품 정보가 없습니다.'}"
                    )
                    report_id = uuid.uuid4().hex
                    st.session_state["visit_reports"].append(
                        {
                            "id": report_id,
                            "institution": selected_hospital_id,
                            "institution_name": selected_hospital["name"],
                            "date": report_date.isoformat(),
                            "time": report_time.strftime("%H:%M"),
                            "visit_purpose": visit_purpose.strip(),
                            "report_type": "방문 일지",
                            "doctor_profile": doctor_profile,
                            "content": content,
                        }
                    )
                    st.session_state["selected_report_id"] = report_id
                    st.session_state["open_report_id"] = None
                    st.session_state["writer_hospital_id"] = None
                    st.session_state["saved_report_notice"] = "방문 일지를 저장했습니다. 목록에서 날짜·시간·목적을 눌러 내용을 확인할 수 있습니다."
                    if persist_data(save_visit_report, st.session_state["visit_reports"][-1]):
                        st.rerun()

if st.session_state.get("saved_report_notice"):
    st.success(st.session_state.pop("saved_report_notice"))
