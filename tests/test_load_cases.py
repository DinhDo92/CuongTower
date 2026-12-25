"""Kiểm thử module gán tải trọng đầu xà & bao nội lực CB1..CB8."""

import unittest

from cuongtower import build_default_library
from cuongtower.cad_io import build_cad_26m_tower_model
from cuongtower.load_cases import (
    build_default_arm_loads,
    build_default_combinations,
    run_envelope_analysis,
)


class TestLoadCasesEnvelope(unittest.TestCase):
    def setUp(self) -> None:
        self.lib = build_default_library()
        self.model = build_cad_26m_tower_model()

    def test_default_loads_and_combos(self) -> None:
        arms = build_default_arm_loads(self.model)
        combos = build_default_combinations(self.model)
        self.assertEqual(len(arms), 5)
        # 3 bình thường + 5 đầu xà × 2 (90° & 45°) + 1 căng dây 1 bên = 14 tổ hợp
        self.assertEqual(len(combos), 14)

    def test_envelope_analysis_runs_all_combos(self) -> None:
        arms = build_default_arm_loads(self.model)
        combos = build_default_combinations(self.model)
        env = run_envelope_analysis(self.model, self.lib, arms, combos)
        self.assertEqual(len(env.member_checks), len(self.model.members))
        self.assertEqual(len(env.leg_reactions_envelope), 4)
        self.assertEqual(len(env.max_deflections_mm), 14)
        self.assertTrue(any(r["Nén max (kN)"] > 0 for r in env.leg_reactions_envelope))


if __name__ == "__main__":
    unittest.main()
