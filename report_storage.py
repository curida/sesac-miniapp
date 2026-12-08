"""방문 일지와 병의원 정보를 로컬 JSON 파일에 보관합니다."""

import json
import logging
from pathlib import Path

import streamlit as st
from pandas import DataFrame
from streamlit_gsheets import GSheetsConnection


DATA_PATH = Path(__file__).resolve().parent / ".local" / "app_data.json"
SHEETS_WORKSHEET = "Records"
LOGGER = logging.getLogger("report_storage")


class SharedStorageError(RuntimeError):
    """공용 Google Sheets 저장소 연결·쓰기 오류입니다."""


def using_google_sheets():
    """비공개 서비스 계정과 스프레드시트가 설정된 경우 공용 저장소를 씁니다."""
    try:
        settings = st.secrets.get("connections", {}).get("gsheets", {})
    except Exception:
        return False
    return bool(settings.get("spreadsheet") and settings.get("type") == "service_account")


def _empty_data():
    return {
        "hospitals": {},
        "visit_reports": [],
        "deleted_report_ids": [],
        "selected_hospital_id": None,
    }


def _read_local_data():
    if not DATA_PATH.exists():
        return _empty_data()

    with DATA_PATH.open("r", encoding="utf-8") as data_file:
        data = json.load(data_file)
    data.setdefault("hospitals", {})
    data.setdefault("visit_reports", [])
    data.setdefault("deleted_report_ids", [])
    data.setdefault("selected_hospital_id", None)
    return data


def _sheets_connection():
    try:
        return st.connection("gsheets", type=GSheetsConnection)
    except Exception as error:
        LOGGER.error("GOOGLE_SHEETS_ERROR error_type=%s", type(error).__name__)
        raise SharedStorageError(
            "Google Sheets 공용 저장소에 연결하지 못했습니다. 비밀 설정, 서비스 계정 권한과 Records 시트를 확인합니다."
        ) from error


def _read_shared_data():
    try:
        rows = _sheets_connection().read(worksheet=SHEETS_WORKSHEET, ttl=0)
        data = _empty_data()
        if rows is None or rows.empty:
            return data
        required = {"record_type", "id", "payload"}
        if not required.issubset(set(rows.columns)):
            raise ValueError("Records 시트 첫 행은 record_type, id, payload 열이어야 합니다.")
        for row in rows.fillna("").to_dict(orient="records"):
            record_type = str(row.get("record_type", ""))
            record_id = str(row.get("id", ""))
            payload = str(row.get("payload", ""))
            if record_type == "hospital" and record_id and payload:
                data["hospitals"][record_id] = json.loads(payload)
            elif record_type == "visit_report" and record_id and payload:
                data["visit_reports"].append(json.loads(payload))
            elif record_type == "deleted_report" and record_id:
                data["deleted_report_ids"].append(record_id)
            elif record_type == "selected_hospital":
                data["selected_hospital_id"] = record_id or None
        return data
    except SharedStorageError:
        raise
    except Exception as error:
        LOGGER.error("GOOGLE_SHEETS_ERROR error_type=%s", type(error).__name__)
        raise SharedStorageError(
            "Google Sheets에서 자료를 읽지 못했습니다. Records 시트의 열 이름과 공유 권한을 확인합니다."
        ) from error


def _write_shared_data(data):
    rows = [["record_type", "id", "payload"]]
    rows.extend(
        ["hospital", hospital_id, json.dumps(hospital, ensure_ascii=False)]
        for hospital_id, hospital in data["hospitals"].items()
    )
    rows.extend(
        ["visit_report", report["id"], json.dumps(report, ensure_ascii=False)]
        for report in data["visit_reports"]
        if report.get("id")
    )
    rows.extend(["deleted_report", report_id, ""] for report_id in data["deleted_report_ids"])
    rows.append(["selected_hospital", data["selected_hospital_id"] or "", ""])
    try:
        sheet_data = DataFrame(rows[1:], columns=rows[0])
        _sheets_connection().update(worksheet=SHEETS_WORKSHEET, data=sheet_data)
    except SharedStorageError:
        raise
    except Exception as error:
        LOGGER.error("GOOGLE_SHEETS_ERROR error_type=%s", type(error).__name__)
        raise SharedStorageError(
            "Google Sheets에 저장하지 못했습니다. 서비스 계정에 스프레드시트 편집 권한이 있는지 확인합니다."
        ) from error


def _read_data():
    return _read_shared_data() if using_google_sheets() else _read_local_data()


def _merge_data(target, source):
    """공용 저장소와 이전 로컬 파일을 ID 기준으로 병합합니다."""
    changed = False
    for hospital_id, hospital in source["hospitals"].items():
        if hospital_id not in target["hospitals"]:
            target["hospitals"][hospital_id] = hospital
            changed = True

    deleted_ids = set(target["deleted_report_ids"])
    for report_id in source["deleted_report_ids"]:
        if report_id not in deleted_ids:
            target["deleted_report_ids"].append(report_id)
            deleted_ids.add(report_id)
            changed = True

    reports = {report.get("id"): report for report in target["visit_reports"] if report.get("id")}
    for report in source["visit_reports"]:
        report_id = report.get("id")
        if report_id and report_id not in deleted_ids and report_id not in reports:
            target["visit_reports"].append(report)
            reports[report_id] = report
            changed = True

    kept_reports = [report for report in target["visit_reports"] if report.get("id") not in deleted_ids]
    if len(kept_reports) != len(target["visit_reports"]):
        target["visit_reports"] = kept_reports
        changed = True

    if not target["selected_hospital_id"] and source["selected_hospital_id"]:
        target["selected_hospital_id"] = source["selected_hospital_id"]
        changed = True
    return changed


def _write_data(data):
    if using_google_sheets():
        _write_shared_data(data)
        return
    DATA_PATH.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = DATA_PATH.with_suffix(".tmp")
    with temporary_path.open("w", encoding="utf-8") as data_file:
        json.dump(data, data_file, ensure_ascii=False, indent=2)
    temporary_path.replace(DATA_PATH)


def load_app_data():
    """설정된 저장소를 읽고, 로컬 기록은 공용 저장소로 한 번 병합합니다."""
    data = _read_data()
    if using_google_sheets():
        local_data = _read_local_data()
        if _merge_data(data, local_data):
            _write_shared_data(data)
    deleted = set(data["deleted_report_ids"])
    return {
        "hospitals": data["hospitals"],
        "visit_reports": [
            report
            for report in data["visit_reports"]
            if report.get("id") not in deleted
        ],
        "selected_hospital_id": data["selected_hospital_id"],
    }


def save_hospital(hospital):
    """병의원 한 곳을 추가하거나 갱신합니다."""
    data = _read_data()
    data["hospitals"][hospital["id"]] = hospital
    _write_data(data)


def save_visit_report(report):
    """보고서 한 건만 추가하거나 수정해 다른 기록을 덮어쓰지 않습니다."""
    data = _read_data()
    report_id = report["id"]
    if report_id in set(data["deleted_report_ids"]):
        return
    reports = {item["id"]: item for item in data["visit_reports"]}
    reports[report_id] = report
    data["visit_reports"] = list(reports.values())
    _write_data(data)


def delete_visit_report(report_id):
    """보고서 한 건을 지우고, 오래된 세션이 다시 저장하지 못하게 기록합니다."""
    data = _read_data()
    data["visit_reports"] = [
        report for report in data["visit_reports"] if report.get("id") != report_id
    ]
    if report_id not in data["deleted_report_ids"]:
        data["deleted_report_ids"].append(report_id)
    _write_data(data)


def save_selected_hospital(hospital_id):
    """다음 접속 때 마지막으로 보던 병의원을 다시 엽니다."""
    data = _read_data()
    data["selected_hospital_id"] = hospital_id
    _write_data(data)


def migrate_missing_data(hospitals, visit_reports, selected_hospital_id=None):
    """기존 앱 세션 자료를 현재 선택된 저장소로 옮깁니다."""
    data = _read_data()
    changed = False
    for hospital_id, hospital in hospitals.items():
        if hospital_id not in data["hospitals"]:
            data["hospitals"][hospital_id] = hospital
            changed = True

    existing_ids = {report.get("id") for report in data["visit_reports"]}
    deleted_ids = set(data["deleted_report_ids"])
    for report in visit_reports:
        report_id = report.get("id")
        if report_id and report_id not in existing_ids and report_id not in deleted_ids:
            data["visit_reports"].append(report)
            existing_ids.add(report_id)
            changed = True

    if not data["selected_hospital_id"] and selected_hospital_id:
        data["selected_hospital_id"] = selected_hospital_id
        changed = True
    if changed:
        _write_data(data)
