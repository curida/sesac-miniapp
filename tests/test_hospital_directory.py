import unittest
from unittest.mock import patch

import hospital_directory


class FakeResponse:
    def __init__(self, content):
        self.content = content

    def raise_for_status(self):
        return None


class HospitalDirectoryTests(unittest.TestCase):
    @patch("requests.get")
    def test_search_decodes_encoded_key_before_requests_encodes_it(self, get):
        get.return_value = FakeResponse(
            b"<response><header><resultCode>00</resultCode></header>"
            b"<body><items><item><yadmNm>\xea\xb0\x80\xec\x83\x81\xeb\xb3\x91\xec\x9b\x90</yadmNm>"
            b"<addr>\xea\xb0\x80\xec\x83\x81\xec\x8b\x9c</addr></item></items></body></response>"
        )

        hospitals = hospital_directory.search_hospitals("가상병원", "fake%2Bkey%3D")

        self.assertEqual(get.call_args.kwargs["params"]["ServiceKey"], "fake+key=")
        self.assertEqual(hospitals[0]["name"], "가상병원")

    def test_authentication_response_has_actionable_message_without_raw_key(self):
        xml = b"""<OpenAPI_ServiceResponse><cmmMsgHeader>
        <returnAuthMsg>SERVICE_KEY_IS_NOT_REGISTERED_ERROR</returnAuthMsg>
        <returnReasonCode>30</returnReasonCode>
        </cmmMsgHeader></OpenAPI_ServiceResponse>"""

        with self.assertRaises(hospital_directory.HospitalDirectoryError) as caught:
            hospital_directory.parse_hospital_results(xml)

        self.assertIn("HIRA_SERVICE_KEY", str(caught.exception))
        self.assertIn("활용신청", str(caught.exception))

    def test_invalid_xml_has_readable_service_error(self):
        with self.assertRaisesRegex(
            hospital_directory.HospitalDirectoryError, "XML로 읽지 못했습니다"
        ):
            hospital_directory.parse_hospital_results(b"not xml")

    def test_unmapped_hira_result_code_is_shown_without_response_body(self):
        xml = b"""<response><header><resultCode>77</resultCode>
        <resultMsg>service error</resultMsg></header></response>"""

        with self.assertRaisesRegex(
            hospital_directory.HospitalDirectoryError, "응답 코드 77"
        ):
            hospital_directory.parse_hospital_results(xml)


if __name__ == "__main__":
    unittest.main()
