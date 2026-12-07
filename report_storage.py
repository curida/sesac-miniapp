"""방문 일지와 병의원 정보를 로컬 JSON 파일에 보관합니다."""

import json
from pathlib import Path


DATA_PATH = Path(__file__).resolve().parent / ".local" / "app_data.json"


def _read_data():
    if not DATA_PATH.exists():
        return {
            "hospitals": {},
            "visit_reports": [],
            "deleted_report_ids": [],
            "selected_hospital_id": None,
        }

    with DATA_PATH.open("r", encoding="utf-8") as data_file:
        data = json.load(data_file)
    data.setdefault("hospitals", {})
    data.setdefault("visit_reports", [])
    data.setdefault("deleted_report_ids", [])
    data.setdefault("selected_hospital_id", None)
    return data


def _write_data(data):
    DATA_PATH.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = DATA_PATH.with_suffix(".tmp")
    with temporary_path.open("w", encoding="utf-8") as data_file:
        json.dump(data, data_file, ensure_ascii=False, indent=2)
    temporary_path.replace(DATA_PATH)


def load_app_data():
    """로컬 저장 자료를 읽습니다. 파일이 없으면 빈 자료를 돌려줍니다."""
    data = _read_data()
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
    """기존 브라우저 세션에만 남아 있던 자료를 로컬 파일로 옮깁니다."""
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
