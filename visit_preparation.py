"""의료기관별 보고서와 방문 준비 프롬프트에 쓰는 순수 함수입니다."""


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
    double_tap_seconds=2.0,
):
    """첫 누름은 선택하고 제한 시간 안의 같은 항목 재누름은 상세 보기로 엽니다."""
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
    matching_reports = reports_for_institution(reports, institution_key or institution)
    if matching_reports:
        history = "\n\n".join(
            f"[{report.get('date', '날짜 미기록')} {report.get('time', '시간 미기록')}]\n"
            f"{report.get('content', '')}"
            for report in matching_reports
        )
    else:
        history = "등록된 이전 방문 보고서가 없습니다."

    confirmed_public_info = public_info.strip() if public_info and public_info.strip() else (
        "공개 의료기관 정보가 입력되지 않았습니다. 해당 정보는 확인할 수 없다고 표시하세요."
    )

    return f"""선택한 의료기관: {institution}

확인된 공개 의료기관 정보:
{confirmed_public_info}

이 의료기관의 이전 방문 보고서 (최신 날짜순):
{history}

방문 준비 보고서를 다음 원칙으로 작성합니다.
- 이 의료기관의 정보와 보고서만 사용합니다. 다른 의료기관의 기록은 참고하지 않습니다.
- 모든 이전 보고서를 검토하되, 가장 최근 보고서의 요청과 상황을 가장 크게 반영합니다.
- 공개 정보가 없거나 확인되지 않은 내용은 확인 불가라고 표시하고, 기관·의약품·논문 관련 사실을 만들어 내지 않습니다.
- 가족 구성, 관심사·취미, 성격, 특이사항은 이전 기록에 명시된 경우에만 적습니다. 기록에 없으면 '기록 없음'이라고 쓰고 추측하지 않습니다.
- 답변은 한국어로 작성하고, 각 항목을 아래 제목으로 나눕니다.

## 방문 목표
## 준비 자료
## 예상 질문과 응대 방향
## 기억할 내용
### 가족 구성
### 관심사·취미
### 성격
### 특이사항
"""


def build_feature2_prompt(institution, report_date, report_time, consultation_note, product_info):
    """상담 메모와 제공된 제품 정보만으로 방문 보고서 초안을 요청합니다."""
    return f"""선택한 병의원: {institution}
상담 날짜·시간: {report_date} {report_time}

상담 기록:
{consultation_note}

제공된 제품 정보:
{product_info}

위 입력만 근거로 한국어 보고서 초안을 작성합니다.
- 상담 핵심, 요청사항, 후속 조치를 구분합니다.
- 다음 방문 목표, 준비 자료, 예상 질문과 응대 방향을 제안합니다.
- 제품 정보에 없는 효능·안전성·허가사항·임상 근거를 만들지 않습니다.
- 자료가 부족한 항목은 확인이 필요하다고 씁니다.

## 상담 핵심
## 요청사항
## 후속 조치
## 다음 방문 목표
## 준비 자료
## 예상 질문과 응대 방향
## 제품 정보
"""
