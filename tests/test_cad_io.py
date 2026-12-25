"""Kiểm thử nhập/xuất DXF và mô hình cột 26m từ bản vẽ CAD người dùng gửi."""

import unittest

from cuongtower import build_default_library
from cuongtower.cad_io import (
    build_cad_26m_tower_model,
    export_tower_to_dxf_bytes,
    import_tower_from_dxf_bytes,
)
from cuongtower.tower_3d import apply_load_case, solve_tower_fem


class TestCadIO(unittest.TestCase):
    def setUp(self) -> None:
        self.lib = build_default_library()

    def test_cad_26m_model_solves(self) -> None:
        model = build_cad_26m_tower_model()
        self.assertAlmostEqual(model.config.total_height_m, 26.0, places=2)
        self.assertEqual(sum(1 for n in model.nodes if n.is_arm_tip), 5)  # 1-1 L/R, 2-2 R, 3-3 L/R
        apply_load_case(model, "90° - Gió vuông góc tuyến")
        solve_tower_fem(model, self.lib)
        self.assertEqual(len(model.reactions_kn), 4)
        self.assertGreater(model.max_top_deflection_mm, 0.0)

    def test_dxf_roundtrip(self) -> None:
        model = build_cad_26m_tower_model()
        dxf_bytes = export_tower_to_dxf_bytes(model, unit_mm=True)
        self.assertGreater(len(dxf_bytes), 5000)

        imported, info = import_tower_from_dxf_bytes(dxf_bytes, auto_scale=True)
        self.assertEqual(info["supports"], 4)
        self.assertAlmostEqual(info["height_m"], 26.0, delta=0.1)
        apply_load_case(imported, "90° - Gió vuông góc tuyến")
        solve_tower_fem(imported, self.lib)
        self.assertGreater(len(imported.members), 100)


if __name__ == "__main__":
    unittest.main()
