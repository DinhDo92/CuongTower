"""Kiểm thử bộ sinh cột thép 3D & giải nội lực FEM 3D của CuongTower."""

import unittest

from cuongtower import build_default_library
from cuongtower.tower_3d import (
    TOWER_PRESETS,
    apply_load_case,
    generate_tower_model,
    optimize_tower_sections,
    solve_tower_fem,
)


class TestTower3D(unittest.TestCase):
    def setUp(self) -> None:
        self.lib = build_default_library()

    def test_all_presets_solve_cleanly(self) -> None:
        for name, cfg in TOWER_PRESETS.items():
            with self.subTest(preset=name):
                model = generate_tower_model(cfg)
                self.assertGreater(len(model.nodes), 30)
                self.assertGreater(len(model.members), 100)
                apply_load_case(model, "90° - Gió vuông góc tuyến")
                solve_tower_fem(model, self.lib)
                self.assertGreater(model.max_top_deflection_mm, 0.0)
                self.assertEqual(len(model.reactions_kn), 4)
                # Tổng phản lực đứng phải cân bằng hợp lý với tải đứng
                total_rz = sum(v[2] for v in model.reactions_kn.values())
                self.assertGreater(total_rz, 0.0)

    def test_optimization_reduces_failed_members(self) -> None:
        model = generate_tower_model(TOWER_PRESETS["110kV - 2 mạch"])
        apply_load_case(model, "90° - Gió vuông góc tuyến")
        logs = optimize_tower_sections(model, self.lib, max_iters=2)
        self.assertGreaterEqual(len(logs), 1)
        failed = sum(1 for m in model.members if m.check and m.check.status != "ĐẠT")
        self.assertEqual(failed, 0)


if __name__ == "__main__":
    unittest.main()
