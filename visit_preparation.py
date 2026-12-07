"""의료기관별 보고서와 방문 준비 프롬프트에 쓰는 순수 함수입니다."""

import re


PROFILE_FIELDS = {
    "의사 이름": ("의사 이름",),
    "나이(추정)": ("나이(추정)", "추정 나이"),
    "가족 구성": ("가족 구성",),
    "관심사/취미": ("관심사/취미", "관심사·취미"),
    "성격": ("성격",),
    "처방 성향": ("처방 성향",),
    "특이사항": ("특이사항",),
    "주요 방문 목적": ("주요 방문 목적", "방문 목적"),
}

PROFILE_OUTPUT_HEADINGS = {
    "의사 이름": "🧑‍⚕️ 의료진 이름",
    "나이(추정)": "🎂 추정 나이",
    "가족 구성": "👥 가족 구성",
    "관심사/취미": "☕ 관심사·취미",
    "성격": "🙂 성격",
    "처방 성향": "💊 처방 성향",
    "특이사항": "📌 특이사항",
    "주요 방문 목적": "🎯 최근 주요 방문 목적",
}


def _profile_from_content(content):
    """일지의 구조화된 의료진 정보 구역에서 입력값을 읽습니다."""
    section = re.search(
        r"(?ms)^##\s*의료진 참고 정보\s*\n(.*?)(?=^##\s|\Z)", content or ""
    )
    if not section:
        return {}

    labels = {
        alias: field
        for field, aliases in PROFILE_FIELDS.items()
        for alias in aliases
    }
    values = {}
    for line in section.group(1).splitlines():
        match = re.match(r"\s*(?:[-*]\s*)?([^:：]+)\s*[:：]\s*(.*?)\s*$", line)
        if not match:
            continue
        field = labels.get(match.group(1).strip())
        value = match.group(2).strip()
        if field and value:
            values[field] = value

    for match in re.finditer(
        r"(?ms)^###\s*(.+?)\s*\n(.*?)(?=^###\s|^##\s|\Z)", section.group(1)
    ):
        field = labels.get(match.group(1).strip())
        value = " ".join(
            line.strip().lstrip("-* ").strip()
            for line in match.group(2).splitlines()
            if line.strip()
        )
        if field and value and field not in values:
            values[field] = value
    return values


def collected_doctor_profile(reports, institution):
    """해당 기관 일지에서 항목별 최신 기재값을 모읍니다.

    최신 일지에서 항목이 비어 있으면 과거의 명시 값을 유지합니다.
    """
    collected = {}
    unavailable_values = {
        "기록 없음",
        "정보 없음",
        "미입력",
        "확인 불가",
        "미확인",
        "미상",
        "모름",
        "없음",
        "해당 없음",
    }
    for report in reports_for_institution(reports, institution):
        if report.get("report_type") == "방문 준비":
            continue
        report_profile = _profile_from_content(report.get("content", ""))
        for field in PROFILE_FIELDS:
            value = report_profile.get(field)
            if not isinstance(value, str):
                continue
            value = value.strip()
            if value and value.casefold() not in unavailable_values and field not in collected:
                collected[field] = value
    return collected


def preserve_known_profile_sections(report, profile):
    """AI 출력의 기억 항목에 저장된 의료진 정보를 그대로 보존합니다."""
    result = report or ""
    memory_pattern = re.compile(
        r"(?m)^#{2,3}\s*(?:👤\s*)?(?:기억할 내용|기억해야 할 고객 정보)\s*$"
    )
    if any(profile.get(field) for field in PROFILE_OUTPUT_HEADINGS) and not re.search(
        memory_pattern, result
    ):
        result = result.rstrip() + "\n\n### 👤 기억해야 할 고객 정보\n"
    elif memory_pattern.search(result):
        result = memory_pattern.sub("### 👤 기억해야 할 고객 정보", result, count=1)

    for field, heading in PROFILE_OUTPUT_HEADINGS.items():
        value = profile.get(field)
        if not value:
            continue
        old_headings = {
            "의사 이름": "의사 이름",
            "나이(추정)": "나이(추정)",
            "가족 구성": "가족 구성",
            "관심사/취미": "관심사·취미",
            "성격": "성격",
            "처방 성향": "처방 성향",
            "특이사항": "특이사항",
            "주요 방문 목적": "최근 주요 방문 목적",
        }
        heading_pattern = "|".join(
            re.escape(label) for label in (heading, old_headings[field])
        )
        section_pattern = re.compile(
            rf"(?ms)(^#{{3,4}}\s*(?:{heading_pattern})\s*\n)(.*?)(?=^#{{3,4}}\s|^##\s|\Z)"
        )
        replacement = f"#### {heading}\n{value}\n\n"
        if section_pattern.search(result):
            result = section_pattern.sub(lambda match: replacement, result, count=1)
            continue
        memory_section = re.search(memory_pattern, result)
        if memory_section:
            insertion = f"\n\n#### {heading}\n{value}\n"
            point = memory_section.end()
            result = result[:point] + insertion + result[point:]
    return result


def remove_clinician_prefix_from_family(report, clinician_name=""):
    """저장된 보고서의 가족 구성에서 의료진 이름 포함 접두어만 화면 표시용으로 제거합니다."""
    result = report or ""
    family_section = re.compile(
        r"(?ms)(^#{3,4}\s*(?:👥\s*)?가족 구성\s*\n)(.*?)(?=^#{3,4}\s|^##\s|\Z)"
    )
    match = family_section.search(result)
    if not match:
        return result

    name_prefix = (
        rf"{re.escape(clinician_name)}\s*(?:(?:원장|의료진)(?:님)?)?\s*포함\s*[,，:：]?\s*"
        if clinician_name
        else r"(?:원장(?:님)?|의료진(?: 본인)?)\s*포함\s*[,，:：]?\s*"
    )
    family_content = re.sub(
        rf"(?m)^(\s*(?:[-*]\s*)?){name_prefix}",
        r"\1",
        match.group(2),
        count=1,
    )
    return result[: match.start(2)] + family_content + result[match.end(2) :]


def reports_for_institution(reports, institution):
    """선택한 의료기관의 보고서만 날짜와 시간 내림차순으로 돌려줍니다."""
    matching = [report for report in reports if report.get("institution") == institution]
    return sorted(
        matching,
        key=lambda report: (report.get("date", ""), report.get("time", "")),
        reverse=True,
    )


def resolve_report_click(
    selected_id,
    last_clicked_id,
    last_clicked_at,
    clicked_id,
    now,
    double_tap_seconds=10.0,
):
    """첫 누름은 선택하고 10초 안에 같은 항목을 다시 누르면 상세 보기로 엽니다."""
    is_second_tap = (
        last_clicked_id == clicked_id
        and last_clicked_at is not None
        and 0 <= now - last_clicked_at <= double_tap_seconds
    )
    if is_second_tap:
        return {
            "selected_id": clicked_id,
            "open_id": clicked_id,
            "last_clicked_id": None,
            "last_clicked_at": None,
        }

    return {
        "selected_id": clicked_id,
        "open_id": None,
        "last_clicked_id": clicked_id,
        "last_clicked_at": now,
    }


def build_feature1_prompt(institution, public_info, reports, institution_key=None):
    """기관 공개 정보와 그 기관의 과거 보고서만 담은 Solar 입력을 만듭니다."""
    matching_reports = [
        report
        for report in reports_for_institution(
            reports, institution_key or institution
        )
        if report.get("report_type") != "방문 준비"
    ]
    if matching_reports:
        history = "\n\n".join(
            f"[{report.get('date', '날짜 미기록')} {report.get('time', '시간 미기록')}]\n"
            f"{report.get('content', '')}"
            for report in matching_reports
        )
    else:
        history = "등록된 이전 방문 보고서가 없습니다."

    doctor_profile = collected_doctor_profile(
        reports, institution_key or institution
    )
    profile_memory = "\n".join(
        f"- {field}: {value}" for field, value in doctor_profile.items()
    ) or "이전 방문 일지에 명시된 의료진 참고 정보가 없습니다."

    confirmed_public_info = public_info.strip() if public_info and public_info.strip() else (
        "공개 의료기관 정보가 입력되지 않았습니다. 해당 정보는 확인할 수 없다고 표시하세요."
    )

    return f"""선택한 의료기관: {institution}

확인된 공개 의료기관 정보:
{confirmed_public_info}

이 의료기관의 이전 방문 보고서 (최신 날짜순):
{history}

이전 방문 일지에서 누적한 의료진 참고 정보 (항목별 최신 기재값):
{profile_memory}

방문 준비 보고서를 다음 원칙으로 작성합니다.
- 이 의료기관의 정보와 보고서만 사용합니다. 다른 의료기관의 기록은 참고하지 않습니다.
- 모든 이전 보고서를 검토하되, 가장 최근 보고서의 요청과 상황을 가장 크게 반영합니다.
- 의료진 정보의 각 항목(의사 이름, 나이(추정), 가족 구성, 관심사·취미, 성격, 처방 성향, 특이사항, 주요 방문 목적)을 서로 독립적으로 확인합니다. 각 항목별로 가장 최근에 실제 값이 적힌 기록을 우선하며, 최신 일지에서 비어 있거나 '기록 없음'·'미입력' 등으로 적힌 경우 과거의 마지막 유효 입력값을 유지합니다. 한 항목의 누락을 이유로 다른 항목을 생략하지 않습니다.
- 누적 정보에 값이 있는 항목은 기억해야 할 고객 정보에 모두 포함하고, 임의로 줄이거나 누락하지 않습니다. 가족 구성에는 기록에 입력된 배우자·자녀 등 가족만 적고 의료진 이름을 앞에 덧붙이지 않습니다.
- 공개 정보가 없거나 확인되지 않은 내용은 확인 불가라고 표시하고, 기관·의약품·논문 관련 사실을 만들어 내지 않습니다.
- 모든 의료진 정보 항목은 이전 기록에 명시된 경우에만 적습니다. 기록에 없는 항목은 '기록 없음'이라고 쓰고 추측하지 않습니다.
- 줄글과 서론을 쓰지 말고 핵심만 짧은 글머리표로 씁니다. 방문 목표는 실행할 항목만, 준비 자료는 자료의 구체적 주제와 요청 여부만 적습니다.
- 준비 자료는 같은 약품명끼리 묶어 약품명을 하위 제목으로 한 번만 표시하고, 그 아래에 관련 자료를 나열합니다. 약품명이 다르면 별도 묶음으로 둡니다.
- 과거 기록에서 실제 요청한 자료는 자료명 뒤에 '(이전 요청)'을 붙입니다. 제품 자료는 어떤 약의 어떤 주제(예: 허가사항 중 용법·용량, 상호작용, 안전성)인지 기록이나 확인된 공개 자료에 근거해 구체화합니다. 근거가 부족하면 내용을 지어내지 말고 '요청 세부 내용 확인'이라고 씁니다.
- 약품의 성분 조합·구성 성분 설명은 준비 자료 목록에 쓰지 않습니다. 요청된 자료의 종류와 구체적인 주제만 간결하게 표시합니다.
- 예상 질문과 응대 방향은 '질문 → 응대 핵심' 형식으로 한 줄씩 적고, 사실 설명은 제공된 근거에 한정합니다.
- 의학적 방문 준비 내용과 의료진·고객 정보는 구분합니다. 네 개의 주요 제목은 같은 제목 단계로, 고객 정보의 항목은 한 단계 작은 제목으로 표시합니다.
- 답변은 한국어로 작성하고, 각 항목을 아래 제목으로 나눕니다.

### 📌 주요 방문 목표
### 📎 준비 자료
### ❓ 예상 질문과 응대 방향
### 👤 기억해야 할 고객 정보
#### 🧑‍⚕️ 의료진 이름
#### 🎂 추정 나이
#### 👥 가족 구성
#### ☕ 관심사·취미
#### 🙂 성격
#### 💊 처방 성향
#### 📌 특이사항
#### 🎯 최근 주요 방문 목적
"""


def build_feature2_prompt(
    institution,
    report_date,
    report_time,
    consultation_note,
    product_info,
    doctor_profile=None,
):
    """상담 메모와 제공된 제품 정보만으로 방문 보고서 초안을 요청합니다."""
    doctor_profile = doctor_profile or {}
    profile = "\n".join(
        f"{label}: {value.strip()}"
        for label, value in doctor_profile.items()
        if isinstance(value, str) and value.strip()
    ) or "입력된 의료진 참고 정보가 없습니다."
    return f"""선택한 병의원: {institution}
방문 날짜·시간: {report_date} {report_time}

사용자가 입력한 의료진 참고 정보:
{profile}

방문 기록:
{consultation_note}

제공된 제품 정보:
{product_info}

위 입력만 근거로 한국어 보고서 초안을 작성합니다.
- 상담 핵심, 요청사항, 후속 조치를 구분합니다.
- 다음 방문 목표, 준비 자료, 예상 질문과 응대 방향을 제안합니다.
- 의사 이름, 추정 나이, 가족 구성, 관심사·취미, 성격, 처방 성향, 특이사항, 주요 방문 목적은 사용자가 입력한 값만 반영합니다. 비어 있는 값은 추측하거나 만들어내지 않습니다.
- 제품 정보에 없는 효능·안전성·허가사항·임상 근거를 만들지 않습니다.
- 자료가 부족한 항목은 확인이 필요하다고 씁니다.

## 의료진 참고 정보
## 상담 핵심
## 요청사항
## 후속 조치
## 다음 방문 목표
## 준비 자료
## 예상 질문과 응대 방향
## 제품 정보
"""
