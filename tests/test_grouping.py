"""Kiểm thử gom nhóm tự động các thanh đồng dạng (4 thanh / 8 thanh đối xứng)."""

import unittest

from cuongtower.cad_io import build_cad_26m_tower_model
from cuongtower.grouping import auto_select_symmetric_groups, build_symmetric_groups
from cuongtower.sections import build_default_library
from cuongtower.tower_3d import TOWER_PRESETS, apply_load_case, generate_tower_model, solve_tower_fem


class TestSymmetricGrouping(unittest.TestCase):
    def test_groups_legs_as_4_and_x_diagonals_as_8(self):
        lib = build_default_library()
        model = generate_tower_model(TOWER_PRESETS["110kV - 1 mạch"])
        apply_load_case(model, "90° - Gió vuông góc tuyến")
        solve_tower_fem(model, lib)

        groups, mem_to_grp = build_symmetric_groups(model)
        self.assertEqual(len(mem_to_grp), len(model.members))
        self.assertEqual(sum(g.count for g in groups), len(model.members))

        # Thanh chính mỗi đốt đều gồm đúng 4 thanh
        leg_groups = [g for g in groups if g.member_type == "Thanh chính"]
        self.assertTrue(all(g.count == 4 for g in leg_groups))

        # Thanh xiên chữ X trên 4 mặt mỗi đốt gồm đúng 8 thanh
        diag_groups = [g for g in groups if g.member_type == "Thanh xiên"]
        self.assertTrue(all(g.count == 8 for g in diag_groups))

    def test_cad_26m_grouping_matches_total_members(self):
        lib = build_default_library()
        model = build_cad_26m_tower_model()
        apply_load_case(model, "90° - Gió vuông góc tuyến")
        solve_tower_fem(model, lib)

        groups, mem_to_grp = build_symmetric_groups(model)
        self.assertEqual(len(mem_to_grp), len(model.members))
        self.assertLess(len(groups), len(model.members) // 2)
        self.assertTrue(any(g.count == 8 for g in groups))
        self.assertTrue(any(g.count == 4 for g in groups))

    def test_auto_select_assigns_uniform_section_per_group(self):
        lib = build_default_library()
        model = generate_tower_model(TOWER_PRESETS["110kV - 1 mạch"])
        apply_load_case(model, "90° - Gió vuông góc tuyến")
        solve_tower_fem(model, lib)

        groups, logs = auto_select_symmetric_groups(model, lib, max_iters=2)
        self.assertGreater(len(logs), 0)
        mem_by_id = {m.id: m for m in model.members}
        for g in groups:
            secs = {mem_by_id[i].section_name for i in g.member_ids}
            self.assertEqual(len(secs), 1, f"Nhóm {g.group_code} không đồng nhất tiết diện: {secs}")


if __name__ == "__main__":
    unittest.main()
