"""건강보험심사평가원 병원정보서비스 검색 결과 처리와 진단 로그입니다."""

import json
import logging
import re
import csv
import io
import streamlit as st
import xml.etree.ElementTree as ET
import zipfile
from datetime import datetime, timezone
from urllib.parse import quote, unquote, urljoin, urlsplit

SEARCH_URL = "https://apis.data.go.kr/B551182/hospInfoServicev2/getHospBasisList"
DATA_PORTAL_BASE_URL = "https://www.data.go.kr"
HOSPITAL_FILEDATA_URL = f"{DATA_PORTAL_BASE_URL}/data/15051059/fileData.do"
HOSPITAL_FILEDATA_ID = "15051059"
HOSPITAL_FILEDATA_DETAIL_ID = "uddi:e1fd9796-73e3-417a-80ff-c082d9fa080f"
LOGGER = logging.getLogger("hospital_directory")


class HospitalDirectoryError(ValueError):
    """HIRA가 반환한 인증·요청 오류를 안전한 안내문으로 전달합니다."""


ERROR_MESSAGES = {
    "01": "공공데이터포털 연계 서버에서 내부 오류가 발생했습니다. 잠시 뒤 다시 검색하고, 반복되면 활용지원센터에 문의합니다.",
    "02": "병원정보서비스 데이터베이스 처리 중 오류가 발생했습니다. 잠시 뒤 다시 검색합니다.",
    "04": "병원정보서비스가 요청 방식이나 연계 응답을 처리하지 못했습니다. 서비스 상태를 확인합니다.",
    "05": "병원정보서비스 또는 연계 서버 응답 시간이 초과되었습니다. 잠시 뒤 다시 검색합니다.",
    "10": "검색 요청값이나 형식이 올바르지 않습니다. 병원 이름과 요청 파라미터를 확인합니다.",
    "11": "병원정보서비스 요청에 필수 항목이 없습니다. 앱의 요청 설정을 확인합니다.",
    "12": "요청한 병원정보서비스 주소가 없거나 폐기되었습니다. 앱의 API 주소와 배포 버전을 확인합니다.",
    "20": "병원정보서비스 이용 권한 또는 인증키 전달을 확인할 수 없습니다. 활용신청 승인 상태와 HIRA_SERVICE_KEY 설정을 확인합니다.",
    "21": "인증키를 일시적으로 사용할 수 없습니다. 공공데이터포털의 키 상태를 확인한 뒤 잠시 후 다시 검색합니다.",
    "22": "병원정보서비스의 일일 호출 한도를 초과했습니다. 한도 초기화 후 다시 검색하거나 트래픽을 확인합니다.",
    "23": "짧은 시간 내 호출 한도를 초과했습니다. 잠시 뒤 다시 검색합니다.",
    "29": "현재 서버 IP의 접근이 차단되었습니다. 공공데이터포털 활용지원센터에 서버 IP 확인을 요청합니다.",
    "30": "인증키가 해당 서비스에 등록되지 않았습니다. Streamlit Secrets의 HIRA_SERVICE_KEY와 활용신청 상태를 확인합니다. URL 인코딩된 키는 자동 처리합니다.",
    "31": "인증키 사용 기한이 만료되었습니다. 공공데이터포털에서 해당 서비스의 이용 기간을 확인합니다.",
    "32": "현재 서버 IP가 서비스에 등록되지 않았습니다. 공공데이터포털 활용지원센터에 IP 등록 여부를 확인합니다.",
    "33": "서비스가 서명되지 않은 요청으로 판단했습니다. 앱의 인증 설정과 API 명세를 확인합니다.",
    "99": "공공데이터포털 또는 병원정보서비스에서 원인을 특정하지 못한 오류가 발생했습니다. 진단 로그의 시간과 오류 코드를 확인합니다.",
}

AUTH_ERROR_CODES = {
    "SERVICE_ACCESS_DENIED_ERROR": "20",
    "SERVICE_KEY_IS_NULL": "20",
    "PERMISSION_DENIED": "20",
    "TEMPORARILY_DISABLE_THE_SERVICEKEY_ERROR": "21",
    "LIMITED_NUMBER_OF_SERVICE_REQUESTS_EXCEEDS_ERROR": "22",
    "LIMITED_NUMBER_OF_SERVICE_REQUESTS_PER_SECOND_EXCEEDS_ERROR": "23",
    "BLACKLIST_IP_ACCESS_ERROR": "29",
    "SERVICE_KEY_IS_NOT_REGISTERED_ERROR": "30",
    "DEADLINE_HAS_EXPIRED_ERROR": "31",
    "UNREGISTERED_IP_ERROR": "32",
    "UNSIGNED_CALL_ERROR": "33",
}

AUTH_ERROR_MESSAGES = {
    "SERVICE_ACCESS_DENIED_ERROR": ERROR_MESSAGES["20"],
    "SERVICE_KEY_IS_NOT_REGISTERED_ERROR": ERROR_MESSAGES["30"],
    "SERVICE_KEY_IS_NULL": "병원정보서비스 요청에 HIRA_SERVICE_KEY가 전달되지 않았습니다. Streamlit Secrets에서 이름과 값이 저장되었는지 확인합니다.",
    "PERMISSION_DENIED": "병원정보서비스 이용 권한이 확인되지 않았습니다. 활용신청 승인 및 이용 상태를 확인합니다.",
    "DEADLINE_HAS_EXPIRED_ERROR": ERROR_MESSAGES["31"],
    "LIMITED_NUMBER_OF_SERVICE_REQUESTS_EXCEEDS_ERROR": ERROR_MESSAGES["22"],
    "LIMITED_NUMBER_OF_SERVICE_REQUESTS_PER_SECOND_EXCEEDS_ERROR": ERROR_MESSAGES["23"],
    "BLACKLIST_IP_ACCESS_ERROR": ERROR_MESSAGES["29"],
    "TEMPORARILY_DISABLE_THE_SERVICEKEY_ERROR": ERROR_MESSAGES["21"],
    "UNREGISTERED_IP_ERROR": ERROR_MESSAGES["32"],
    "UNSIGNED_CALL_ERROR": ERROR_MESSAGES["33"],
}

RESULT_MESSAGE_CODES = {
    "APPLICATION_ERROR": "01",
    "DB_ERROR": "02",
    "HTTP_ERROR": "04",
    "SERVICETIMEOUT_ERROR": "05",
    "INVALID_REQUEST_PARAMETER_ERROR": "10",
    "NO_MANDATORY_REQUEST_PARAMETERS_ERROR": "11",
    "NO_OPENAPI_SERVICE_ERROR": "12",
    **AUTH_ERROR_CODES,
    "UNKNOWN_ERROR": "99",
}


def _clean_provider_message(message, service_key=None, search_query=None):
    """공급자 메시지에서 키와 URL 쿼리를 제거하고 로그 길이를 제한합니다."""
    message = (message or "").strip()
    sensitive_values = set()
    if service_key:
        value = service_key.strip()
        sensitive_values.add(value)
        for _ in range(2):
            value = unquote(value)
            sensitive_values.add(value)
    if search_query:
        value = search_query.strip()
        sensitive_values.update({value, quote(value), quote(value, safe="")})
    for candidate in sorted(sensitive_values, key=len, reverse=True):
        if candidate:
            message = message.replace(candidate, "[민감정보]")
    message = re.sub(r"https?://\S+", "[요청주소 생략]", message)
    message = re.sub(r"(?i)(servicekey|api_key|key)\s*[=:]\s*[^\s,;&]+", r"\1=[값 생략]", message)
    return message[:400]


def _log_error(*, result_code="", auth_code="", reason_code="", http_status=None,
               provider_message="", service_key=None, search_query=None, error_type="",
               error_detail="", event="hira_hospital_search_error", endpoint=None):
    """운영 로그에는 진단 메타데이터만 남기고 검색어·응답 원문·키는 기록하지 않습니다."""
    record = {
        "event": event,
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "endpoint": endpoint or urlsplit(SEARCH_URL).path,
        "http_status": http_status,
        "result_code": str(result_code or "")[:40],
        "auth_code": str(auth_code or "")[:80],
        "reason_code": str(reason_code or "")[:40],
        "provider_message": _clean_provider_message(provider_message, service_key, search_query),
        "error_type": str(error_type or "")[:100],
        "error_detail": str(error_detail or "")[:160],
    }
    LOGGER.error("HIRA_API_ERROR %s", json.dumps(record, ensure_ascii=False, separators=(",", ":")))


def _exception_type_chain(error):
    """예외 체인에서 클래스명만 추려 연결/DNS/TLS 계층 진단에 사용합니다."""
    names = []
    current = error
    seen = set()
    while current is not None and id(current) not in seen and len(names) < 5:
        seen.add(id(current))
        names.append(type(current).__name__)
        reason = getattr(current, "reason", None)
        if reason is not None and not isinstance(reason, str):
            names.append(type(reason).__name__)
        current = current.__cause__ or current.__context__
    return " > ".join(dict.fromkeys(names))


def _request_failure_message(error):
    """예외 원문(URL에 키가 들어갈 수 있음)을 숨기고 실패 단계를 구분합니다."""
    error_name = type(error).__name__
    if error_name in {"ConnectTimeout", "ReadTimeout", "Timeout"}:
        return f"병원정보서비스 응답 시간이 초과되었습니다 ({error_name}). 배포 서버와 제공기관의 응답 상태를 확인합니다."
    if error_name == "TooManyRedirects":
        return "병원정보서비스 연결이 리다이렉트 한도를 초과했습니다 (TooManyRedirects). 서비스 주소와 제공기관 상태를 확인합니다."
    if error_name == "ConnectionError":
        return "배포 서버에서 병원정보서비스 연결을 수립하지 못했습니다 (ConnectionError). DNS·TLS·외부 통신 또는 제공기관 상태를 확인합니다."
    return f"병원정보서비스 요청을 완료하지 못했습니다 ({error_name}). 배포 서버의 네트워크와 제공기관 상태를 확인합니다."


def _service_error(root, *, service_key=None, search_query=None, http_status=None):
    auth_code = (root.findtext(".//returnAuthMsg") or "").strip()
    reason_code = (root.findtext(".//returnReasonCode") or "").strip()
    result_code = (root.findtext(".//header/resultCode") or "").strip()
    result_message = (root.findtext(".//header/resultMsg") or "").strip()
    if not result_code:
        result_code = (root.findtext(".//cmmMsgHeader/errMsg") or "").strip()
    if not result_message:
        result_message = (root.findtext(".//cmmMsgHeader/returnAuthMsg") or "").strip()

    normalized_auth = auth_code.upper()
    normalized_result = result_code.upper()
    normalized_message = result_message.upper()
    if normalized_result not in RESULT_MESSAGE_CODES and normalized_message in RESULT_MESSAGE_CODES:
        normalized_result = normalized_message
    auth_symbol = normalized_auth if normalized_auth in AUTH_ERROR_CODES else ""
    result_symbol = normalized_result if normalized_result in AUTH_ERROR_CODES else ""
    if auth_symbol or result_symbol:
        error_symbol = auth_symbol or result_symbol
        code = AUTH_ERROR_CODES[error_symbol]
        message = AUTH_ERROR_MESSAGES.get(error_symbol) or ERROR_MESSAGES[code]
    elif normalized_auth:
        code = reason_code if reason_code in ERROR_MESSAGES else ""
        message = ERROR_MESSAGES.get(code) or f"병원정보서비스 인증 오류({normalized_auth})입니다. 활용신청 상태와 인증 설정을 확인합니다."
    elif normalized_result in {"00", "0", "NORMAL_CODE", ""}:
        if http_status is None or http_status < 400:
            return None
        code = "04"
        message = ERROR_MESSAGES[code]
    else:
        code = RESULT_MESSAGE_CODES.get(normalized_result, normalized_result if normalized_result.isdigit() else "99")
        if code == "03":  # 정상적인 검색 결과 없음
            return None
        message = ERROR_MESSAGES.get(code)
        if message is None:
            message = f"병원정보서비스가 요청을 처리하지 못했습니다 (응답 코드 {result_code}). 공공데이터포털 제공기관 오류 코드와 진단 로그를 확인합니다."
        if code == "99" or code not in ERROR_MESSAGES:
            provider_detail = _clean_provider_message(result_message, service_key, search_query)
            if provider_detail:
                message = f"{message} 제공기관 응답: {provider_detail}"

    _log_error(
        result_code=result_code or code,
        auth_code=auth_code,
        reason_code=reason_code,
        http_status=http_status,
        provider_message=result_message,
        service_key=service_key,
        search_query=search_query,
    )
    return message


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
    except requests.RequestException as error:
        detail = _exception_type_chain(error)
        _log_error(service_key=normalized_key, search_query=query,
                   error_type=type(error).__name__, error_detail=detail)
        raise HospitalDirectoryError(_request_failure_message(error)) from error

    try:
        response.raise_for_status()
    except requests.HTTPError as error:
        try:
            root = ET.fromstring(response.content)
        except ET.ParseError:
            status_code = getattr(response, "status_code", None)
            _log_error(http_status=response.status_code, service_key=normalized_key,
                       search_query=query, error_type=type(error).__name__,
                       error_detail="non_xml_http_response")
            if status_code in {401, 403}:
                raise HospitalDirectoryError(ERROR_MESSAGES["20"]) from error
            if status_code == 429:
                raise HospitalDirectoryError(ERROR_MESSAGES["22"]) from error
            raise HospitalDirectoryError(
                f"병원정보서비스가 HTTP {status_code} 응답으로 요청을 거부했습니다. "
                "제공기관 상태와 Streamlit Cloud 로그의 같은 시각 기록을 확인합니다."
            ) from error
        message = _service_error(root, service_key=normalized_key, http_status=response.status_code)
        raise HospitalDirectoryError(message or ERROR_MESSAGES["04"]) from error

    return parse_hospital_results(response.content, service_key=normalized_key,
                                  search_query=query, http_status=getattr(response, "status_code", 200))


def parse_hospital_results(xml_content, *, service_key=None, search_query=None, http_status=None):
    """HIRA 병원정보서비스 XML에서 선택용 기관 ID, 이름, 공개 주소를 추립니다."""
    try:
        root = ET.fromstring(xml_content)
    except ET.ParseError as error:
        _log_error(service_key=service_key, http_status=http_status,
                   error_type=type(error).__name__)
        raise HospitalDirectoryError(
            "병의원 검색 응답을 XML로 읽지 못했습니다. HIRA 응답 형식과 서비스 상태를 확인합니다."
        ) from error

    message = _service_error(root, service_key=service_key, search_query=search_query,
                             http_status=http_status)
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


@st.cache_data(ttl=86400, show_spinner=False)
def _download_hospital_directory_csv():
    """공공데이터포털의 최신 HIRA 파일데이터에서 병원 목록만 읽습니다."""
    import requests

    session = requests.Session()
    headers = {
        "User-Agent": "Mozilla/5.0 (compatible; HIRA-hospital-search/1.0)",
        "Referer": HOSPITAL_FILEDATA_URL,
    }
    try:
        metadata_response = session.post(
            urljoin(DATA_PORTAL_BASE_URL, "/tcs/dss/selectFileDataDownload.do"),
            data={
                "publicDataDetailPk": HOSPITAL_FILEDATA_DETAIL_ID,
                "publicDataPk": HOSPITAL_FILEDATA_ID,
                "atchFileId": "",
                "fileDetailSn": "1",
                "publicDataTyCode": "PR0051",
            },
            headers=headers,
            timeout=(10, 30),
        )
        metadata_response.raise_for_status()
        metadata = metadata_response.json()
        file_id = metadata.get("atchFileId")
        file_info = metadata.get("dataSetFileDetailInfo") or {}
        file_number = str(metadata.get("fileDetailSn") or file_info.get("fileDetailSn") or "1")
        file_name = str(file_info.get("dataNm") or "")
        if metadata.get("status") is not True or not file_id:
            raise ValueError("공공데이터포털에서 최신 병원 CSV 정보를 받지 못했습니다.")

        limit_response = session.post(
            urljoin(DATA_PORTAL_BASE_URL, "/cmm/cmm/check-limit.json"),
            data={"atchFileId": file_id, "fileDetailSn": file_number},
            headers=headers,
            timeout=(10, 20),
        )
        limit_response.raise_for_status()
        limit_status = limit_response.json()
        if limit_status.get("needCaptcha"):
            raise ValueError("공공데이터포털이 다운로드 확인 절차를 요청했습니다.")

        file_response = session.get(
            urljoin(DATA_PORTAL_BASE_URL, "/cmm/cmm/fileDownload.do"),
            params={
                "atchFileId": file_id,
                "fileDetailSn": file_number,
                "dataNm": file_name,
            },
            headers=headers,
            timeout=(10, 120),
        )
        file_response.raise_for_status()
        if not file_response.content.startswith(b"PK\x03\x04"):
            raise ValueError("포털 다운로드 응답이 ZIP 파일이 아닙니다.")

        with zipfile.ZipFile(io.BytesIO(file_response.content)) as archive:
            hospital_csv = next(
                (
                    entry
                    for entry in archive.infolist()
                    if "병원정보서비스" in entry.filename and entry.filename.casefold().endswith(".csv")
                ),
                None,
            )
            if hospital_csv is None:
                raise ValueError("다운로드 파일에 병원정보 CSV가 없습니다.")

            hospitals = []
            with archive.open(hospital_csv) as binary_file:
                text_file = io.TextIOWrapper(binary_file, encoding="cp949", newline="")
                reader = csv.DictReader(text_file)
                required_columns = {"암호화요양기호", "요양기관명", "주소"}
                if not reader.fieldnames or not required_columns.issubset(reader.fieldnames):
                    raise ValueError("병원정보 CSV의 열 구성이 예상과 다릅니다.")
                for row in reader:
                    name = (row.get("요양기관명") or "").strip()
                    if not name:
                        continue
                    address = (row.get("주소") or "").strip()
                    hospital_id = (row.get("암호화요양기호") or "").strip() or f"{name}|{address}"
                    hospitals.append({"id": hospital_id, "name": name, "address": address})
        if not hospitals:
            raise ValueError("병원정보 CSV에서 검색 가능한 병원 목록이 비어 있습니다.")
        date_match = re.search(r"(20\d{2})[.\-/ ]?(\d{1,2})", file_name)
        data_date = (
            f"{date_match.group(1)}년 {int(date_match.group(2))}월 기준"
            if date_match
            else "포털 최신 등록 자료 기준"
        )
        return tuple(hospitals), data_date
    except requests.RequestException as error:
        _log_error(
            event="hira_csv_fallback_download_error",
            endpoint="/tcs/dss/selectFileDataDownload.do",
            error_type=type(error).__name__,
            error_detail=_exception_type_chain(error),
        )
        raise HospitalDirectoryError(
            f"공공데이터포털의 병원 CSV 파일을 내려받지 못했습니다 ({type(error).__name__})."
        ) from error
    except (ValueError, KeyError, json.JSONDecodeError, zipfile.BadZipFile) as error:
        _log_error(
            event="hira_csv_fallback_download_error",
            endpoint="/cmm/cmm/fileDownload.do",
            error_type=type(error).__name__,
            error_detail=str(error),
        )
        raise HospitalDirectoryError(str(error)) from error
    finally:
        session.close()


def search_hospitals_csv(query):
    """공식 분기별 CSV로 병의원을 검색하고 기준일과 함께 돌려줍니다."""
    hospitals, data_date = _download_hospital_directory_csv()
    normalized_query = query.strip().casefold()
    results = [
        hospital.copy()
        for hospital in hospitals
        if normalized_query in hospital["name"].casefold()
    ][:20]
    return results, data_date


def search_hospitals_with_fallback(query, service_key=None):
    """실시간 검색을 우선하고, 실패하면 공식 분기별 CSV로 전환합니다."""
    import requests

    primary_error = None
    if service_key:
        try:
            return search_hospitals(query, service_key), "HIRA 실시간 검색"
        except (HospitalDirectoryError, requests.RequestException) as error:
            primary_error = error
    try:
        results, data_date = search_hospitals_csv(query)
        if primary_error:
            source = (
                f"HIRA 실시간 검색 오류: {primary_error} · "
                f"CSV 대체 검색 사용 ({data_date})"
            )
        else:
            source = f"CSV 대체 검색 ({data_date})"
        return results, source
    except HospitalDirectoryError as csv_error:
        if primary_error:
            raise HospitalDirectoryError(
                f"실시간 검색과 CSV 대체 검색이 모두 실패했습니다. "
                f"실시간 오류: {primary_error} CSV 오류: {csv_error}"
            ) from csv_error
        raise
