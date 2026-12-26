"""Numerical and rendering invariants for six synthetic, domain-specific examples."""

import sys
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "examples"))
import domain_examples as cases
from plot_utils import publication_style
from validate_figure import audit_figure


class DomainExamplesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tables = cases.synthetic_tables()
        cls.derived, cls.fractions = cases.derive(cls.tables)

    def test_same_cycle_efficiency_and_gap(self):
        frame = self.tables["battery"].copy()
        frame.loc[0, "charge_mah_g"] = 0
        ce = cases.coulombic_efficiency(frame)
        self.assertTrue(np.isnan(ce.iloc[0]))
        self.assertTrue(np.isnan(ce.iloc[22]))
        self.assertAlmostEqual(ce.iloc[4], 100 * frame.discharge_mah_g.iloc[4] / frame.charge_mah_g.iloc[4])

    def test_pca_centering_scores_variance_and_no_imputation(self):
        frame = self.tables["pca"]
        scores, loadings, fractions, center, scale = cases.principal_components(frame)
        expected = (frame[cases.FEATURES].values - center) / scale
        np.testing.assert_allclose(expected, scores @ loadings.T, atol=1e-11)
        np.testing.assert_allclose(scores.mean(axis=0), 0, atol=1e-11)
        # Four features are built from three independent directions. Relative error is undefined at rank zero.
        np.testing.assert_allclose(scores.var(axis=0, ddof=1) / len(cases.FEATURES), fractions,
                                   rtol=1e-12, atol=8 * np.finfo(float).eps)
        self.assertLess(fractions[-1], 1e-24)
        np.testing.assert_allclose(loadings.T @ loadings, np.eye(4), atol=2e-14)
        self.assertAlmostEqual(fractions.sum(), 1)
        self.assertTrue(np.all(np.diff(fractions) <= 0))
        missing = frame.copy()
        missing.loc[0, cases.FEATURES[0]] = np.nan
        with self.assertRaisesRegex(ValueError, "No imputation"):
            cases.principal_components(missing)
        with self.assertRaisesRegex(ValueError, "constant"):
            cases.principal_components(frame.assign(viscosity_mpa_s=2))

    def test_pareto_ties_and_infeasible_candidates(self):
        result = cases.pareto_mask([1, 1, 1, 2, 2, 3, 4], [3, 3, 2, 3, 4, 100, 5], [1, 1, 1, 1, 1, 0, 1])
        self.assertEqual(result.tolist(), [True, True, False, False, True, False, True])
        data = self.derived["pareto"]
        self.assertEqual(data.loc[data.nondominated, "candidate"].tolist(), list("ABDGI"))
        with self.assertRaisesRegex(ValueError, "finite"):
            cases.pareto_mask([2, 3], [4, np.nan], [1, 1])

    def test_six_panel_geometry_and_unchanged_scan_order(self):
        with publication_style():
            fig = cases.build(cases.DOMAINS, self.tables, self.derived, self.fractions)
            self.addCleanup(cases.plt.close, fig)
            report = audit_figure(fig)
            self.assertEqual(report["warnings"], [])
            capacity, ce, lsv, drt, xps, pca, pareto = fig.axes
            self.assertTrue(capacity.get_shared_x_axes().joined(capacity, ce))
            self.assertTrue(np.isnan(capacity.lines[0].get_ydata()[22]))
            np.testing.assert_array_equal(lsv.lines[0].get_xdata(), self.tables["lsv"].potential_v)
            np.testing.assert_array_equal(lsv.lines[0].get_ydata(), self.tables["lsv"].current_ma)
            self.assertEqual(drt.get_xscale(), "log")
            self.assertGreater(np.min(drt.lines[0].get_xdata()), 0)
            self.assertTrue(xps.xaxis_inverted())
            np.testing.assert_array_equal(xps.lines[0].get_xdata(), self.tables["xps"].binding_energy_ev)
            self.assertEqual(sum(len(c.get_offsets()) for c in pca.collections), len(self.tables["pca"]))
            self.assertEqual(sum(len(c.get_offsets()) for c in pareto.collections), len(self.tables["pareto"]))

    def test_negative_relaxation_times_rejected(self):
        tables = dict(self.tables)
        tables["drt"] = tables["drt"].copy()
        tables["drt"].loc[1, "tau_s"] = -1
        self.addCleanup(cases.plt.close, "all")
        with self.assertRaisesRegex(ValueError, "positive"):
            cases.build(["drt"], tables, self.derived, self.fractions)


if __name__ == "__main__":
    unittest.main()
