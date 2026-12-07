# 미니 앱: Streamlit 화면 하나에 Solar 호출을 이은 앱입니다.
# 실행: uv run streamlit run app.py
# "바꿀 자리" 주석 세 곳을 내 주제에 맞게 바꿉니다.
import os
import time
import uuid
import xml.etree.ElementTree as ET
from datetime import datetime

import requests
import streamlit as st
from dotenv import load_dotenv

from hospital_directory import search_hospitals
from solar import chat
from visit_preparation import (
    build_feature1_prompt,
    build_feature2_prompt,
    reports_for_institution,
    resolve_report_click,
)

# 바꿀 자리: SYSTEM_PROMPT 와 생성 파라미터
SYSTEM_PROMPT = (
    "너는 제약 영업사원의 의료기관 방문 준비를 돕는다. "
    "입력된 공개 정보와 선택한 의료기관의 이전 보고서만 근거로 사용한다. "
    "가장 최근 기록을 가장 크게 반영하고, 기록에 없는 사실이나 개인 정보를 추측하지 않는다. "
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
    return result["choices"][0]["message"]["content"]


def feature_2(institution, report_date, report_time, consultation_note, product_info):
    user_prompt = build_feature2_prompt(
        institution, report_date, report_time, consultation_note, product_info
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
    return None


load_dotenv(".env", override=True)  # 화면을 다시 그릴 때마다 .env 를 다시 읽습니다

# 바꿀 자리: 화면 글(탭 제목, 제목, 설명, 입력 칸 이름, 버튼 글자, 안내 문장)
st.set_page_config(page_title="제약영업 방문 준비")
st.title("제약영업 방문 준비 보고서")
st.write("병의원을 검색하고 상담 보고서를 관리해 다음 방문을 준비합니다.")
if not os.getenv("UPSTAGE_API_KEY"):
    st.warning("API 키가 없습니다. " + KEY_HELP)

st.session_state.setdefault("hospitals", {})
st.session_state.setdefault("visit_reports", [])
st.session_state.setdefault("hospital_search_results", [])
st.session_state.setdefault("selected_hospital_id", None)
st.session_state.setdefault("selected_report_id", None)
st.session_state.setdefault("open_report_id", None)
st.session_state.setdefault("last_clicked_report_id", None)
st.session_state.setdefault("last_clicked_report_at", None)
st.session_state.setdefault("edit_report_id", None)
st.session_state.setdefault("writer_hospital_id", None)
st.session_state.setdefault("draft_reports", {})
st.session_state.setdefault("visit_prep_results", {})

for saved_report in st.session_state["visit_reports"]:
    saved_report.setdefault("id", uuid.uuid4().hex)

selected_hospital_id = st.session_state["selected_hospital_id"]
selected_hospital = st.session_state["hospitals"].get(selected_hospital_id)
prep_results = st.session_state["visit_prep_results"]

if st.button(
    "방문 준비 보고서 생성",
    type="primary",
    disabled=selected_hospital is None,
):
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
            prep_results[selected_hospital_id] = answer

if selected_hospital_id in prep_results:
    st.subheader("방문 준비 보고서")
    st.markdown(prep_results[selected_hospital_id])

with st.form("hospital_search_form"):
    hospital_query = st.text_input("병의원 이름 검색")
    search_submitted = st.form_submit_button("병의원 검색")
if not os.getenv("HIRA_SERVICE_KEY"):
    st.caption("HIRA_SERVICE_KEY 가 설정되지 않으면 현재 세션에 등록된 병의원에서 검색합니다.")

if search_submitted:
    query = hospital_query.strip()
    if not query:
        st.info("검색할 병의원 이름을 입력합니다.")
    elif os.getenv("HIRA_SERVICE_KEY"):
        try:
            st.session_state["hospital_search_results"] = search_hospitals(
                query, os.getenv("HIRA_SERVICE_KEY")
            )
            if not st.session_state["hospital_search_results"]:
                st.info("검색 결과가 없습니다.")
        except requests.RequestException:
            st.error("병의원 검색 서비스에 연결하지 못했습니다. 잠시 뒤 다시 검색합니다.")
            st.session_state["hospital_search_results"] = []
        except (ET.ParseError, ValueError):
            st.error("병의원 검색 결과를 읽지 못했습니다. 검색 인증 정보와 이용 신청 상태를 확인합니다.")
            st.session_state["hospital_search_results"] = []
    else:
        st.session_state["hospital_search_results"] = [
            hospital
            for hospital in st.session_state["hospitals"].values()
            if query.casefold() in hospital["name"].casefold()
        ]
        st.info("HIRA_SERVICE_KEY 가 없어 현재 등록된 병의원 목록에서 검색했습니다.")
        if not st.session_state["hospital_search_results"]:
            st.info("검색 결과가 없습니다. 병의원을 직접 등록하거나 HIRA 검색 인증 정보를 설정합니다.")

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
        st.success("병의원을 등록했습니다. 아래 이름 버튼을 눌러 선택합니다.")

search_results = st.session_state["hospital_search_results"]
if search_results:
    st.subheader("검색 결과")
    for hospital in search_results:
        columns = st.columns([3, 5])
        with columns[0]:
            if st.button(hospital["name"], key=f"select_hospital_{hospital['id']}"):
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
                st.session_state["edit_report_id"] = None
                selected_hospital_id = hospital["id"]
                selected_hospital = hospital
        with columns[1]:
            if hospital.get("address"):
                st.caption(hospital["address"])

selected_hospital_id = st.session_state["selected_hospital_id"]
selected_hospital = st.session_state["hospitals"].get(selected_hospital_id)
if selected_hospital is None:
    st.info("병의원 검색 결과에서 병의원 이름을 눌러 선택합니다.")
else:
    st.markdown(f"### {selected_hospital['name']}")
    if selected_hospital.get("address"):
        st.caption(f"주소: {selected_hospital['address']}")
    if selected_hospital.get("public_info"):
        st.caption("병의원 정보 출처: 건강보험심사평가원 병원정보서비스 또는 직접 등록")

    st.text_area(
        "추가 공개 정보",
        help="확인된 공개 정보만 입력합니다. 입력 내용은 현재 앱 세션에서 선택한 병의원에 연결됩니다.",
        key=f"public_info_{selected_hospital_id}",
    )

    toolbar = st.columns(2)
    with toolbar[0]:
        if st.button("수정", key="edit_selected_report"):
            if st.session_state["selected_report_id"]:
                st.session_state["edit_report_id"] = st.session_state["selected_report_id"]
            else:
                st.info("먼저 목록에서 수정할 보고서를 한 번 누릅니다.")
    with toolbar[1]:
        if st.button("작성", key="write_new_report"):
            st.session_state["writer_hospital_id"] = selected_hospital_id

    hospital_reports = reports_for_institution(
        st.session_state["visit_reports"], selected_hospital_id
    )
    st.subheader("방문 보고서 목록")
    st.caption("등록·승인한 보고서는 현재 앱 세션 동안 유지됩니다.")
    if not hospital_reports:
        st.info("저장된 보고서가 없습니다. 작성 버튼으로 새 일지를 시작합니다.")
    else:
        for report in hospital_reports:
            first_line = (report.get("content", "").splitlines() or ["보고서"])[0]
            selected_mark = "선택됨 · " if report["id"] == st.session_state["selected_report_id"] else ""
            label = f"{selected_mark}{report['date']} {report['time']} · {first_line[:50]}"
            if st.button(label, key=f"select_report_{report['id']}"):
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

    if st.session_state["selected_report_id"]:
        st.caption("보고서가 선택되었습니다. 수정 버튼으로 내용을 편집하거나, 같은 항목을 다시 누르면 상세 내용을 봅니다.")

    open_report = next(
        (
            report
            for report in hospital_reports
            if report["id"] == st.session_state["open_report_id"]
        ),
        None,
    )
    if open_report:
        st.markdown("#### 보고서 내용")
        st.markdown(open_report["content"])

    edit_report = next(
        (
            report
            for report in hospital_reports
            if report["id"] == st.session_state["edit_report_id"]
        ),
        None,
    )
    if edit_report:
        with st.form(f"edit_report_form_{edit_report['id']}"):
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
                edit_report["content"] = edited_content.strip()
                st.session_state["edit_report_id"] = None
                st.session_state["saved_report_notice"] = "보고서를 수정했습니다."
                st.rerun()

    draft = st.session_state["draft_reports"].get(selected_hospital_id)
    writer_open = st.session_state["writer_hospital_id"] == selected_hospital_id
    if writer_open:
        st.markdown("#### 새 일지 보고서 작성")
        with st.form(f"new_report_form_{selected_hospital_id}"):
            report_date = st.date_input(
                "상담 날짜",
                value=datetime.now().date(),
                key=f"new_report_date_{selected_hospital_id}",
            )
            report_time = st.time_input(
                "상담 시간",
                value=datetime.now().time().replace(second=0, microsecond=0),
                key=f"new_report_time_{selected_hospital_id}",
            )
            consultation_note = st.text_area(
                "상담 기록", key=f"new_report_note_{selected_hospital_id}"
            )
            product_info = st.text_area(
                "제품 정보", key=f"new_report_product_{selected_hospital_id}"
            )
            create_draft = st.form_submit_button("보고서 초안 생성")

        if create_draft:
            if not consultation_note.strip() or not product_info.strip():
                st.info("상담 기록과 제품 정보를 입력합니다. Solar 는 호출하지 않습니다.")
            elif st.session_state["draft_reports"].get(selected_hospital_id):
                st.info("검토 중인 초안을 먼저 승인·저장한 뒤 새 보고서를 작성합니다.")
            else:
                draft_content = run_feature(
                    feature_2,
                    selected_hospital["name"],
                    report_date.isoformat(),
                    report_time.strftime("%H:%M"),
                    consultation_note.strip(),
                    product_info.strip(),
                )
                if draft_content:
                    st.session_state["draft_reports"][selected_hospital_id] = {
                        "id": uuid.uuid4().hex,
                        "institution": selected_hospital_id,
                        "institution_name": selected_hospital["name"],
                        "date": report_date.isoformat(),
                        "time": report_time.strftime("%H:%M"),
                        "content": draft_content,
                        "version": 0,
                    }
                    st.info("초안이 생성되었습니다. 내용을 검토하고 필요하면 수정 요청을 입력합니다.")
                    st.rerun()

    draft = st.session_state["draft_reports"].get(selected_hospital_id)
    if draft:
        st.markdown("#### 보고서 초안 검토")
        st.caption(f"{draft['date']} {draft['time']} · 승인 전에는 저장되지 않습니다.")
        draft_key = f"draft_content_{draft['id']}_{draft['version']}"
        draft_content = st.text_area(
            "보고서 내용",
            value=draft["content"],
            key=draft_key,
            height=300,
        )
        revision_request = st.text_area(
            "수정 요청 (선택)", key=f"revision_request_{draft['id']}_{draft['version']}"
        )
        review_buttons = st.columns(2)
        with review_buttons[0]:
            revise_clicked = st.button("수정 요청 반영", key=f"revise_{draft['id']}_{draft['version']}")
        with review_buttons[1]:
            approve_clicked = st.button("검토 완료 후 승인·저장", key=f"approve_{draft['id']}_{draft['version']}")

        if revise_clicked:
            if not revision_request.strip():
                st.info("반영할 수정 요청을 입력합니다.")
            else:
                revised_content = run_feature(
                    revise_report, draft_content, revision_request.strip()
                )
                if revised_content:
                    draft["content"] = revised_content
                    draft["version"] += 1
                    st.session_state["draft_reports"][selected_hospital_id] = draft
                    st.info("수정본이 준비되었습니다. 다시 검토한 뒤 승인합니다.")
                    st.rerun()

        if approve_clicked:
            approved_content = draft_content.strip()
            if not approved_content:
                st.info("보고서 내용을 입력한 뒤 승인합니다.")
            else:
                report_id = uuid.uuid4().hex
                st.session_state["visit_reports"].append(
                    {
                        "id": report_id,
                        "institution": draft["institution"],
                        "institution_name": draft["institution_name"],
                        "date": draft["date"],
                        "time": draft["time"],
                        "content": approved_content,
                    }
                )
                st.session_state["selected_report_id"] = report_id
                st.session_state["draft_reports"].pop(selected_hospital_id, None)
                st.session_state["writer_hospital_id"] = None
                st.session_state["saved_report_notice"] = "보고서를 승인하고 저장했습니다."
                st.rerun()

if st.session_state.get("saved_report_notice"):
    st.success(st.session_state.pop("saved_report_notice"))
