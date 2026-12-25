"""Kiểm thử phân tích dao động riêng 3D (Mode 1..10)."""

import unittest

from cuongtower.cad_io import build_cad_26m_tower_model
from cuongtower.modal import run_modal_analysis
from cuongtower.sections import build_default_library
from cuongtower.tower_3d import TOWER_PRESETS, generate_tower_model


class TestModalAnalysis(unittest.TestCase):
    def test_computes_10_ascending_modes_26m(self):
        lib = build_default_library()
        model = build_cad_26m_tower_model()
        res = run_modal_analysis(model, lib, n_modes=10, extra_mass_pct=22.0)

        self.assertEqual(len(res.modes), 10)
        self.assertGreater(res.total_mass_kg, 2500.0)
        # Tần số tăng dần và trong dải thực tế của cột thép 110kV 26m (1.5–4.5 Hz cho Mode 1)
        freqs = [m.freq_hz for m in res.modes]
        self.assertEqual(freqs, sorted(freqs))
        self.assertGreater(freqs[0], 0.5)
        self.assertLess(freqs[0], 8.0)
        self.assertAlmostEqual(res.modes[0].period_s, 1.0 / freqs[0], places=2)

    def test_extra_arm_mass_lowers_first_frequency(self):
        lib = build_default_library()
        model = generate_tower_model(TOWER_PRESETS["110kV - 1 mạch"])
        res_light = run_modal_analysis(model, lib, n_modes=5, arm_extra_mass_kg=0.0)
        res_heavy = run_modal_analysis(model, lib, n_modes=5, arm_extra_mass_kg=300.0)
        self.assertLess(res_heavy.modes[0].freq_hz, res_light.modes[0].freq_hz)


if __name__ == "__main__":
    unittest.main()
