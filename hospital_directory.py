"""건강보험심사평가원 병원정보서비스 검색 결과 처리입니다."""

import xml.etree.ElementTree as ET
from urllib.parse import unquote

SEARCH_URL = "https://apis.data.go.kr/B551182/hospInfoServicev2/getHospBasisList"


class HospitalDirectoryError(ValueError):
    """HIRA가 반환한 인증·요청 오류를 안전한 안내문으로 전달합니다."""


AUTH_ERROR_MESSAGES = {
    "SERVICE_ACCESS_DENIED_ERROR": (
        "병원정보서비스 이용 권한이 확인되지 않았습니다. 공공데이터포털에서 "
        "‘건강보험심사평가원_병원정보서비스’ 활용신청 승인 및 이용 상태를 확인합니다."
    ),
    "SERVICE_KEY_IS_NOT_REGISTERED_ERROR": (
        "이 인증키가 병원정보서비스에 등록되지 않았습니다. Streamlit Secrets의 "
        "HIRA_SERVICE_KEY 값과 해당 API의 활용신청 상태를 확인합니다. "
        "URL 인코딩된 키는 자동으로 처리합니다."
    ),
    "SERVICE_KEY_IS_NULL": (
        "병원정보서비스 요청에 HIRA_SERVICE_KEY가 전달되지 않았습니다. "
        "Streamlit Secrets에서 이름과 값이 저장되었는지 확인합니다."
    ),
    "PERMISSION_DENIED": (
        "병원정보서비스 이용 권한이 확인되지 않았습니다. 활용신청 승인 및 이용 상태를 확인합니다."
    ),
    "DEADLINE_HAS_EXPIRED_ERROR": (
        "병원정보서비스 인증키의 이용 기한이 만료되었습니다. 공공데이터포털에서 "
        "이용 기간과 갱신 가능 여부를 확인합니다."
    ),
    "LIMITED_NUMBER_OF_SERVICE_REQUESTS_EXCEEDS_ERROR": (
        "병원정보서비스의 일일 호출 한도를 초과했습니다. 한도가 초기화된 뒤 다시 검색합니다."
    ),
    "LIMITED_NUMBER_OF_SERVICE_REQUESTS_PER_SECOND_EXCEEDS_ERROR": (
        "병원정보서비스의 짧은 시간 호출 한도를 초과했습니다. 잠시 뒤 다시 검색합니다."
    ),
    "BLACKLIST_IP_ACCESS_ERROR": (
        "병원정보서비스가 현재 서버의 접근을 차단했습니다. 공공데이터포털 활용지원센터에 문의합니다."
    ),
}


def _service_error(root):
    auth_code = (root.findtext(".//returnAuthMsg") or "").strip()
    reason_code = (root.findtext(".//returnReasonCode") or "").strip()
    result_code = (root.findtext(".//header/resultCode") or "").strip()

    if auth_code:
        message = AUTH_ERROR_MESSAGES.get(auth_code)
        if message:
            return message
        return (
            f"병원정보서비스 인증 오류({auth_code})입니다. "
            "해당 API의 활용신청 상태와 인증키 설정을 확인합니다."
        )

    if result_code in {"00", "0", ""}:
        return None
    if reason_code == "20" or result_code == "20":
        return AUTH_ERROR_MESSAGES["SERVICE_ACCESS_DENIED_ERROR"]
    if reason_code == "30" or result_code == "30":
        return AUTH_ERROR_MESSAGES["SERVICE_KEY_IS_NOT_REGISTERED_ERROR"]
    if reason_code == "31" or result_code == "31":
        return AUTH_ERROR_MESSAGES["DEADLINE_HAS_EXPIRED_ERROR"]
    if result_code in {"22", "23", "29"}:
        code_map = {
            "22": "LIMITED_NUMBER_OF_SERVICE_REQUESTS_EXCEEDS_ERROR",
            "23": "LIMITED_NUMBER_OF_SERVICE_REQUESTS_PER_SECOND_EXCEEDS_ERROR",
            "29": "BLACKLIST_IP_ACCESS_ERROR",
        }
        return AUTH_ERROR_MESSAGES[code_map[result_code]]

    if result_code == "10":
        return "병원정보서비스가 검색 요청값을 거부했습니다. 병원 이름과 요청 파라미터를 확인합니다."
    if result_code == "12":
        return "병원정보서비스의 요청 주소를 찾지 못했습니다. 배포된 앱이 최신 코드인지 확인합니다."
    if result_code == "05":
        return "병원정보서비스 연결이 지연되었습니다. 잠시 뒤 다시 검색합니다."
    if result_code == "01":
        return "병원정보서비스 내부 오류가 발생했습니다. 잠시 뒤 다시 검색합니다."
    if result_code:
        return (
            f"병원정보서비스가 요청을 처리하지 못했습니다 (응답 코드 {result_code}). "
            "공공데이터포털의 오류 코드와 활용신청 상태를 확인합니다."
        )
    return "병원정보서비스가 검색 요청을 처리하지 못했습니다. 요청 조건을 확인합니다."


def search_hospitals(query, service_key):
    """HIRA 병원정보서비스에서 이름으로 병의원을 검색합니다."""
    import requests

    if not service_key:
        raise HospitalDirectoryError("병의원 검색 인증 정보가 설정되지 않았습니다.")

    # requests가 쿼리 값을 인코딩하므로, 포털의 Encoding 키도 먼저 원문으로 풉니다.
    normalized_key = service_key.strip()
    for _ in range(2):
        decoded_key = unquote(normalized_key)
        if decoded_key == normalized_key:
            break
        normalized_key = decoded_key

    try:
        response = requests.get(
            SEARCH_URL,
            params={
                "ServiceKey": normalized_key,
                "yadmNm": query,
                "pageNo": 1,
                "numOfRows": 20,
            },
            timeout=15,
        )
        response.raise_for_status()
    except requests.HTTPError as error:
        response = error.response
        if response is not None:
            try:
                root = ET.fromstring(response.content)
                message = _service_error(root)
            except ET.ParseError:
                message = None
            if message:
                raise HospitalDirectoryError(message) from error
        if response is not None and response.status_code in {401, 403}:
            raise HospitalDirectoryError(
                "병원정보서비스가 요청을 거부했습니다. 활용신청 승인 상태와 Streamlit Secrets를 확인합니다."
            ) from error
        raise
    return parse_hospital_results(response.content)


def parse_hospital_results(xml_content):
    """HIRA 병원정보서비스 XML에서 선택용 기관 ID, 이름, 공개 주소를 추립니다."""
    try:
        root = ET.fromstring(xml_content)
    except ET.ParseError as error:
        raise HospitalDirectoryError(
            "병의원 검색 응답을 XML로 읽지 못했습니다. HIRA 응답 형식과 서비스 상태를 확인합니다."
        ) from error

    message = _service_error(root)
    if message:
        raise HospitalDirectoryError(message)

    hospitals = []
    for item in root.findall(".//item"):
        name = (item.findtext("yadmNm") or "").strip()
        if not name:
            continue
        address = (item.findtext("addr") or "").strip()
        hospital_id = (item.findtext("ykiho") or "").strip() or f"{name}|{address}"
        hospitals.append({"id": hospital_id, "name": name, "address": address})
    return hospitals
