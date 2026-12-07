import unittest

try:
    import visit_preparation
except ModuleNotFoundError:
    visit_preparation = None


class FeatureOnePromptTests(unittest.TestCase):
    def test_prompt_uses_all_selected_reports_newest_first_and_excludes_other_institutions(self):
        self.assertIsNotNone(visit_preparation, "방문 준비 프롬프트 기능이 아직 없습니다")

        reports = [
            {
                "institution": "가상종합병원 A",
                "date": "2026-11-20",
                "time": "10:00",
                "content": "오래된 기록: 제품 안내 자료 요청",
            },
            {
                "institution": "가상종합병원 A",
                "date": "2026-12-01",
                "time": "14:00",
                "content": "최신 기록: 허가사항 자료 요청",
            },
            {
                "institution": "가상병원 B",
                "date": "2026-12-03",
                "time": "09:00",
                "content": "다른 기관 기록: 포함되면 안 됨",
            },
        ]

        prompt = visit_preparation.build_feature1_prompt(
            "가상종합병원 A", "가상 진료과 정보", reports
        )

        self.assertIn("오래된 기록: 제품 안내 자료 요청", prompt)
        self.assertIn("최신 기록: 허가사항 자료 요청", prompt)
        self.assertNotIn("다른 기관 기록", prompt)
        self.assertLess(
            prompt.index("최신 기록: 허가사항 자료 요청"),
            prompt.index("오래된 기록: 제품 안내 자료 요청"),
        )
        self.assertIn("최근", prompt)

    def test_prompt_requires_report_sections_and_limits_memory_to_recorded_facts(self):
        self.assertIsNotNone(visit_preparation, "방문 준비 프롬프트 기능이 아직 없습니다")

        prompt = visit_preparation.build_feature1_prompt("가상종합병원 A", "", [])

        for section in (
            "방문 목표",
            "준비 자료",
            "예상 질문",
            "응대 방향",
            "기억해야 할 고객 정보",
        ):
            self.assertIn(section, prompt)
        self.assertIn("가족 구성", prompt)
        self.assertIn("추측하지", prompt)
        self.assertIn("공개 정보", prompt)

    def test_missing_profile_details_are_added_after_ai_report_generation(self):
        self.assertIsNotNone(visit_preparation, "의료진 정보 보완 기능이 아직 없습니다")

        report = "### 📌 주요 방문 목표\n- 허가사항 자료 확인"
        profile = {"의사 이름": "가상의사 A", "나이(추정)": "50대"}

        completed = visit_preparation.preserve_known_profile_sections(report, profile)

        self.assertIn("### 👤 기억해야 할 고객 정보", completed)
        self.assertIn("#### 🧑‍⚕️ 의료진 이름\n가상의사 A", completed)
        self.assertIn("#### 🎂 추정 나이\n50대", completed)

    def test_report_click_selects_once_and_opens_on_second_tap(self):
        self.assertIsNotNone(visit_preparation, "보고서 목록 동작 기능이 아직 없습니다")
        click_handler = getattr(visit_preparation, "resolve_report_click", None)
        self.assertTrue(callable(click_handler), "보고서 두 번 누르기 처리가 아직 없습니다")

        first_tap = click_handler(
            selected_id=None,
            last_clicked_id=None,
            last_clicked_at=None,
            clicked_id="report-a",
            now=10.0,
        )
        self.assertEqual(first_tap["selected_id"], "report-a")
        self.assertIsNone(first_tap["open_id"])

        second_tap = click_handler(
            selected_id=first_tap["selected_id"],
            last_clicked_id=first_tap["last_clicked_id"],
            last_clicked_at=first_tap["last_clicked_at"],
            clicked_id="report-a",
            now=15.0,
        )
        self.assertEqual(second_tap["open_id"], "report-a")

    def test_feature2_prompt_uses_consultation_and_product_info_without_inventing_claims(self):
        self.assertIsNotNone(visit_preparation, "기능 2 초안 프롬프트가 아직 없습니다")
        prompt_builder = getattr(visit_preparation, "build_feature2_prompt", None)
        self.assertTrue(callable(prompt_builder), "기능 2 초안 프롬프트가 아직 없습니다")

        prompt = prompt_builder(
            "가상종합병원 A",
            "2026-12-07",
            "10:00",
            "허가사항 안내자료를 요청함. 다음 방문 전 준비 상황을 확인해 달라고 함.",
            "가상제품 B, 포장 단위 10정",
        )

        for section in ("상담 핵심", "요청사항", "후속 조치"):
            self.assertIn(section, prompt)
        self.assertIn("가상제품 B", prompt)
        self.assertIn("효능", prompt)


try:
    import hospital_directory
except ModuleNotFoundError:
    hospital_directory = None


class HospitalDirectoryTests(unittest.TestCase):
    def test_hospital_search_results_include_selectable_name_and_address(self):
        self.assertIsNotNone(hospital_directory, "병의원 검색 처리 기능이 아직 없습니다")
        parser = getattr(hospital_directory, "parse_hospital_results", None)
        self.assertTrue(callable(parser), "병의원 검색 결과를 읽는 기능이 아직 없습니다")

        xml = """<response><header><resultCode>00</resultCode></header><body><items>
        <item><ykiho>encrypted-id-1</ykiho><yadmNm>가상병원 A</yadmNm>
        <addr>가상시 가상구</addr><telno>000-0000-0000</telno></item>
        </items></body></response>"""
        hospitals = parser(xml)

        self.assertEqual(hospitals[0]["id"], "encrypted-id-1")
        self.assertEqual(hospitals[0]["name"], "가상병원 A")
        self.assertEqual(hospitals[0]["address"], "가상시 가상구")
        self.assertNotIn("telno", hospitals[0])


if __name__ == "__main__":
    unittest.main()
