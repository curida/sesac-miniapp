"""건강보험심사평가원 병원정보서비스 검색 결과 처리입니다."""

import xml.etree.ElementTree as ET

SEARCH_URL = "https://apis.data.go.kr/B551182/hospInfoServicev2/getHospBasisList"


def search_hospitals(query, service_key):
    """HIRA 병원정보서비스에서 이름으로 병의원을 검색합니다."""
    import requests

    if not service_key:
        raise ValueError("병의원 검색 인증 정보가 설정되지 않았습니다.")
    response = requests.get(
        SEARCH_URL,
        params={"ServiceKey": service_key, "yadmNm": query, "pageNo": 1, "numOfRows": 20},
        timeout=15,
    )
    response.raise_for_status()
    return parse_hospital_results(response.content)


def parse_hospital_results(xml_content):
    """HIRA 병원정보서비스 XML에서 선택용 기관 ID, 이름, 공개 주소를 추립니다."""
    root = ET.fromstring(xml_content)
    result_code = root.findtext(".//header/resultCode")
    if result_code and result_code not in {"00", "0"}:
        message = root.findtext(".//header/resultMsg") or "병의원 검색에 실패했습니다."
        raise ValueError(message)

    hospitals = []
    for item in root.findall(".//item"):
        name = (item.findtext("yadmNm") or "").strip()
        if not name:
            continue
        address = (item.findtext("addr") or "").strip()
        hospital_id = (item.findtext("ykiho") or "").strip() or f"{name}|{address}"
        hospitals.append({"id": hospital_id, "name": name, "address": address})
    return hospitals
