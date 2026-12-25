"""Kiểm thử tính năng cập nhật thư viện thép hình, hiệu chỉnh thanh chính và nhập tay lực đầu cột."""

import tempfile
import unittest
from pathlib import Path

from cuongtower.frame_3d import solve_tower_frame_3d
from cuongtower.sections import (
    Section,
    build_default_library,
    build_library_with_custom,
    delete_custom_section,
    reset_custom_sections,
    save_custom_section,
)
from cuongtower.tower_3d import (
    TOWER_PRESETS,
    apply_load_case,
    apply_manual_top_loads,
    generate_tower_model,
    solve_tower_fem,
)


class TestCustomFeatures(unittest.TestCase):
    def test_custom_section_persistence(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "custom_sections.json"
            sec = Section.from_angle("HL", 130, 10, steel_grade="Q345B", note="Test custom")
            save_custom_section(sec, path=path)

            lib = build_library_with_custom(path=path)
            self.assertIn("HL130x10", lib)
            self.assertAlmostEqual(lib.get("HL130x10").area_cm2, 25.0, places=2)

            delete_custom_section("HL130x10", path=path)
            lib2 = build_library_with_custom(path=path)
            self.assertNotIn("HL130x10", lib2)

            delete_custom_section("L45x4", path=path)
            lib3 = build_library_with_custom(path=path)
            self.assertNotIn("L45x4", lib3)

            reset_custom_sections(path=path)
            lib4 = build_library_with_custom(path=path)
            self.assertIn("L45x4", lib4)
            self.assertNotIn("HL130x10", lib4)

    def test_manual_top_loads_and_moments(self):
        lib = build_default_library()
        model = generate_tower_model(TOWER_PRESETS["110kV - 1 mạch"])
        apply_load_case(model, "90° - Gió vuông góc tuyến")

        ids, moments = apply_manual_top_loads(
            model,
            fx_kn=40.0,
            fy_kn=0.0,
            fz_kn=-20.0,
            mode="replace",
            target="top_corners",
            mx_knm=12.0,
        )
        self.assertEqual(len(ids), 4)
        self.assertAlmostEqual(sum(model.nodal_loads_kn[i][0] for i in ids), 40.0, places=4)
        self.assertAlmostEqual(sum(model.nodal_loads_kn[i][2] for i in ids), -20.0, places=4)
        self.assertAlmostEqual(sum(moments[i][0] for i in ids), 12.0, places=4)

        solve_tower_fem(model, lib)
        m_tu, base_m = solve_tower_frame_3d(model, lib, support_type="fixed", nodal_moments_knm=moments)
        self.assertTrue(len(m_tu) > 0)
        self.assertEqual(len(base_m), 4)
        self.assertTrue(any(abs(v) > 0.01 for v in m_tu.values()))

    def test_edit_leg_sections(self):
        lib = build_default_library()
        model = generate_tower_model(TOWER_PRESETS["110kV - 1 mạch"])
        apply_load_case(model, "90° - Gió vuông góc tuyến")
        for m in model.members:
            if m.member_type == "Thanh chính":
                m.section_name = "HL150x10"
        solve_tower_fem(model, lib)
        legs = [m for m in model.members if m.member_type == "Thanh chính"]
        self.assertTrue(all(m.section_name == "HL150x10" for m in legs))
        self.assertTrue(all(m.check is not None for m in legs))


if __name__ == "__main__":
    unittest.main()
