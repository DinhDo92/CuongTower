"""Kiểm thử lõi tính toán TCVN 5575:2024 và xuất báo cáo của CuongTower."""

import unittest

from cuongtower import build_default_library
from cuongtower.design_engine import (
    MemberInput,
    auto_select_section,
    check_batch,
    check_member,
    compute_phi_tcvn5575,
    get_sample_d242_members,
)
from cuongtower.reporting import export_report_excel_bytes, export_report_html


class TestDesignEngine(unittest.TestCase):
    def setUp(self) -> None:
        self.lib = build_default_library()

    def test_phi_curve_behavior(self) -> None:
        self.assertEqual(compute_phi_tcvn5575(10.0, f_mpa=233.3), 1.0)
        phi_40 = compute_phi_tcvn5575(40.0, f_mpa=309.5)
        phi_100 = compute_phi_tcvn5575(100.0, f_mpa=309.5)
        phi_180 = compute_phi_tcvn5575(180.0, f_mpa=233.3)
        self.assertGreater(phi_40, phi_100)
        self.assertGreater(phi_100, phi_180)
        self.assertGreater(phi_180, 0.1)

    def test_check_hl200x25_member(self) -> None:
        inp = MemberInput(
            group_id="6",
            member_name="33",
            member_type="Thanh chính",
            section_name="HL200x25",
            length_m=1.96,
            mu=1.0,
            n_max_kn=1400.0,
            n_min_kn=-2030.0,
        )
        res = check_member(inp, self.lib)
        self.assertEqual(res.status, "ĐẠT")
        self.assertLess(res.hsud, 1.0)
        self.assertAlmostEqual(res.lambda_tt, 196.0 / res.rmin_cm, delta=0.2)

    def test_auto_select_finds_valid_section(self) -> None:
        inp = MemberInput(
            group_id="X",
            member_name="Test",
            member_type="Thanh chính",
            section_name="L45x4",
            length_m=1.8,
            mu=1.0,
            n_max_kn=500.0,
            n_min_kn=-1000.0,
        )
        best, _ = auto_select_section(inp, self.lib, allowed_series=("L", "HL"))
        self.assertIsNotNone(best)
        self.assertEqual(best.status, "ĐẠT")

    def test_report_exports(self) -> None:
        results = check_batch(get_sample_d242_members(), self.lib)
        xlsx = export_report_excel_bytes(results, project_name="Test D242-70new")
        html = export_report_html(results, project_name="Test D242-70new")
        self.assertGreater(len(xlsx), 5000)
        self.assertIn("CUONGTOWER", html)
        self.assertIn("kN", html)
        self.assertIn("MPa", html)


if __name__ == "__main__":
    unittest.main()
