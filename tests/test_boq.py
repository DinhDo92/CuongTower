"""Kiểm thử công thức bảng tổng hợp vật liệu (so khớp chính xác tỷ lệ 15% / 7% / 4.2% từ bản vẽ CAD)."""

import unittest

from cuongtower.boq import BOQFactors, compute_material_boq
from cuongtower.design_engine import MemberCheckResult


def _dummy_res(section: str, weight_kg: float) -> MemberCheckResult:
    return MemberCheckResult(
        group_id="1", member_name="1", member_type="Thanh chính",
        section_name=section, series="L", steel_grade="SS400",
        area_cm2=10.0, rmin_cm=2.0, weight_kg=weight_kg,
        length_m=1.0, mu=1.0, l_tt_cm=100.0, lambda_tt=50.0,
        lambda_limit=120.0, phi=0.85, f_mpa=233.3, f_allow_mpa=233.3,
        n_max_kn=0.0, n_min_kn=0.0, n_max_kgf=0.0, n_min_kgf=0.0,
        m_max_knm=0.0, m_min_knm=0.0, m_max_kgcm=0.0, m_min_kgcm=0.0, w_cm3=10.0,
        sigma_max_mpa=0.0, sigma_min_mpa=0.0,
        sigma_max_kgf_cm2=0.0, sigma_min_kgf_cm2=0.0,
        th_max="CB1", th_min="CB1", hsud_stress=0.0, hsud_slender=0.4, hsud=0.0,
        bolt_grade="5.6", bolts_m16=2, bolts_m20=2, bolts_m24=2, status="ĐẠT",
    )


class TestBOQ(unittest.TestCase):
    def test_matches_cad_boq_percentages_exactly(self) -> None:
        # Số liệu thực tế từ bảng List of Material trên bản vẽ CAD của người dùng
        items = [
            _dummy_res("HL120x8", 771.49),
            _dummy_res("L100x7", 434.50),
            _dummy_res("L90x6", 234.26),
            _dummy_res("L70x6", 9.19),
            _dummy_res("L65x5", 301.92),
            _dummy_res("L60x5", 1634.03),
            _dummy_res("L50x4", 503.89),
            _dummy_res("L45x4", 31.61),
        ]
        boq = compute_material_boq(items, BOQFactors(plates_pct=15.0, bolts_pct=7.0, galvanize_pct=4.2))
        self.assertAlmostEqual(boq["angles_kg"], 3920.89, places=2)
        self.assertAlmostEqual(boq["plates_kg"], 588.13, places=2)
        self.assertAlmostEqual(boq["bolts_kg"], 274.46, places=2)
        self.assertAlmostEqual(boq["galvanize_kg"], 200.91, places=2)
        self.assertAlmostEqual(boq["total_kg"], 4984.39, places=2)


if __name__ == "__main__":
    unittest.main()
