"""Kiểm thử đối chiếu thư viện tiết diện CuongTower với báo cáo mẫu D242-70new (SGE TOWER)."""

import unittest

from cuongtower import build_default_library, get_bolt_spec, get_steel_grade
from cuongtower.materials import get_bolt_grade


# Giá trị đọc trực tiếp từ báo cáo mẫu D242-70new (trang 17-27)
D242_REFERENCE = [
    ("L45x4", 3.44, 0.89),
    ("L50x4", 3.84, 0.99),
    ("L60x4", 4.64, 1.19),
    ("L65x5", 6.25, 1.29),
    ("L70x6", 8.04, 1.38),
    ("L75x6", 8.64, 1.48),
    ("L80x6", 9.24, 1.58),
    ("L90x6", 10.44, 1.79),
    ("L100x7", 13.51, 1.98),
    ("L120x8", 18.56, 2.38),
    ("HL120x8", 18.56, 2.38),
    ("HL150x10", 29.00, 2.98),
    ("HL175x15", 50.25, 3.45),
    ("HL200x20", 76.00, 3.93),
    ("HL200x25", 93.75, 3.91),
]


class TestCuongTowerLibrary(unittest.TestCase):
    def setUp(self) -> None:
        self.lib = build_default_library()

    def test_matches_d242_reference_sections(self) -> None:
        for name, expected_area, expected_rmin in D242_REFERENCE:
            with self.subTest(section=name):
                sec = self.lib.get(name)
                self.assertAlmostEqual(sec.area_cm2, expected_area, places=2)
                self.assertAlmostEqual(sec.rmin_cm, expected_rmin, places=2)

    def test_has_both_l_and_hl(self) -> None:
        l_items = self.lib.all(series="L")
        hl_items = self.lib.all(series="HL")
        self.assertGreaterEqual(len(l_items), 40)
        self.assertGreaterEqual(len(hl_items), 30)

    def test_suggest_smallest(self) -> None:
        sec = self.lib.suggest_smallest(min_area_cm2=12.0, min_rmin_cm=1.9, series="L")
        self.assertIsNotNone(sec)
        self.assertEqual(sec.name, "L100x7")

    def test_materials_and_bolts(self) -> None:
        ss400 = get_steel_grade("SS400")
        q345b = get_steel_grade("Q345B")
        self.assertGreater(q345b.f_mpa(16.0), ss400.f_mpa(16.0))

        m16 = get_bolt_spec("M16")
        g56 = get_bolt_grade("5.6")
        self.assertGreater(m16.shear_capacity_kn(g56, 1), 40.0)


if __name__ == "__main__":
    unittest.main()
