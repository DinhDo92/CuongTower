"""Kiểm thử bộ giải Khung không gian 3D (6 DOF) & chân cột Ngàm (có M_tư và Mx/My/Mz)."""

import unittest

from cuongtower import build_default_library
from cuongtower.cad_io import build_cad_26m_tower_model
from cuongtower.frame_3d import solve_tower_frame_3d
from cuongtower.tower_3d import apply_load_case


class TestFrame3D(unittest.TestCase):
    def setUp(self) -> None:
        self.lib = build_default_library()

    def test_fixed_base_produces_base_moments_and_m_tu(self) -> None:
        model = build_cad_26m_tower_model()
        apply_load_case(model, "90° - Gió vuông góc tuyến")
        m_tu, base_m = solve_tower_frame_3d(model, self.lib, support_type="fixed")
        self.assertEqual(len(m_tu), len(model.members))
        self.assertEqual(len(base_m), 4)
        # Chân cột ngàm phải có mô-men phản lực khác 0
        max_bm = max(max(abs(v[0]), abs(v[1]), abs(v[2])) for v in base_m.values())
        self.assertGreater(max_bm, 0.01)
        # Một số thanh phải có mô-men uốn M_tư > 0
        self.assertGreater(max(m_tu.values()), 0.01)

    def test_pinned_base_has_zero_base_moments(self) -> None:
        model = build_cad_26m_tower_model()
        apply_load_case(model, "90° - Gió vuông góc tuyến")
        _, base_m = solve_tower_frame_3d(model, self.lib, support_type="pinned")
        max_bm = max(max(abs(v[0]), abs(v[1]), abs(v[2])) for v in base_m.values())
        self.assertAlmostEqual(max_bm, 0.0, places=2)


if __name__ == "__main__":
    unittest.main()
