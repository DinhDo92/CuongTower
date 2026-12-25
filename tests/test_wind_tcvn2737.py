"""Kiểm thử module tính tải trọng gió theo TCVN 2737:2023."""

import unittest

from cuongtower.wind_tcvn2737 import (
    LOCATION_PRESETS,
    WIND_ZONES,
    WindSpec2737,
    compute_wire_wind_kn,
    k_ze_tcvn2737,
    wind_pressure_kn_m2,
)


class TestWindTCVN2737(unittest.TestCase):
    def test_all_63_provinces_loaded(self) -> None:
        # 63 tỉnh/thành phố + 1 mục "Tự chọn vùng gió"
        self.assertEqual(len(LOCATION_PRESETS), 64)

    def test_zone_values_increase(self) -> None:
        self.assertLess(WIND_ZONES["I"]["w0_kpa"], WIND_ZONES["II"]["w0_kpa"])
        self.assertLess(WIND_ZONES["II"]["w0_kpa"], WIND_ZONES["III"]["w0_kpa"])
        self.assertLess(WIND_ZONES["III"]["w0_kpa"], WIND_ZONES["IV"]["w0_kpa"])
        self.assertLess(WIND_ZONES["IV"]["w0_kpa"], WIND_ZONES["V"]["w0_kpa"])

    def test_k_ze_terrain_and_height(self) -> None:
        # Tại cùng độ cao, địa hình A (trống trải) > B > C (che chắn)
        ka = k_ze_tcvn2737(20.0, "A")
        kb = k_ze_tcvn2737(20.0, "B")
        kc = k_ze_tcvn2737(20.0, "C")
        self.assertGreater(ka, kb)
        self.assertGreater(kb, kc)
        # Càng lên cao, k(z_e) càng tăng
        self.assertGreater(k_ze_tcvn2737(40.0, "B"), k_ze_tcvn2737(10.0, "B"))

    def test_wire_wind_force_positive(self) -> None:
        spec = WindSpec2737(zone="II", terrain="B", w0_kpa=0.95, wind_span_m=350.0)
        p20 = wind_pressure_kn_m2(20.0, spec)
        f_phase = compute_wire_wind_kn(20.0, 21.6, 1, spec)
        self.assertGreater(p20, 1.0)
        self.assertGreater(f_phase, 5.0)


if __name__ == "__main__":
    unittest.main()
