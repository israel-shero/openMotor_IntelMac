"""
test/unit/presentation.py — PLOT-01 generic axis presentation tests.

Headless (Agg), synthetic non-propulsion data only. Covers selectable
horizontal coordinates with independent vertical selection, axis
ranges, linear/log scales, labels, ticks, grid, the optional secondary
(twin) axis, explicit rejection of incompatible inputs (values never
altered), and unchanged defaults. Mirrors the standalone SRM 1D
PLOT-01 component conventions (israel-shero/srm_1d_Ivan#49).
"""

import os
import unittest

import numpy as np

try:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    HAS_MATPLOTLIB = True
except ImportError:  # pragma: no cover
    HAS_MATPLOTLIB = False

from motorlib.presentation import (  # noqa: E402
    AxisControls,
    PresentationError,
    apply_controls,
    apply_secondary_controls,
    plot_series,
    resolve_series,
)


def _series():
    return {
        "sample_index": np.array([1.0, 2.0, 5.0, 10.0, 20.0, 50.0]),
        "elapsed_min": np.array([0.5, 1.0, 2.5, 5.0, 10.0, 25.0]),
        "sensor_a": np.array([20.0, 21.0, 19.0, 23.0, 22.0, 24.0]),
        "sensor_b": np.array([55.0, 54.0, 56.0, 53.0, 52.0, 51.0]),
        "signal": np.array([1.0, 0.8, 0.5, 0.2, 0.05, 0.01]),
        "with_zero": np.array([0.0, 1.0, 2.0, 3.0, 4.0, 5.0]),
        "with_negative": np.array([-1.0, 1.0, 2.0, 3.0, 4.0, 5.0]),
    }


@unittest.skipUnless(HAS_MATPLOTLIB, "matplotlib not available")
class TestPresentationControls(unittest.TestCase):
    def setUp(self):
        self.series = _series()

    def tearDown(self):
        plt.close("all")

    # ---- selectable x, independent y ---------------------------------

    def test_selectable_horizontal_coordinate(self):
        fig, ax1, ax2 = plot_series(self.series, "sample_index", "sensor_a")
        self.assertIsNone(ax2)
        np.testing.assert_array_equal(ax1.lines[0].get_xdata(),
                                      self.series["sample_index"])
        self.assertEqual(ax1.get_xlabel(), "sample_index")
        self.assertEqual(ax1.get_ylabel(), "sensor_a")
        plt.close(fig)

        fig, ax2p, _ = plot_series(self.series, "elapsed_min", "sensor_a")
        np.testing.assert_array_equal(ax2p.lines[0].get_xdata(),
                                      self.series["elapsed_min"])
        self.assertEqual(ax2p.get_xlabel(), "elapsed_min")
        np.testing.assert_array_equal(ax2p.lines[0].get_ydata(),
                                      self.series["sensor_a"])
        plt.close(fig)

    def test_independent_multiple_y_series(self):
        fig, ax, _ = plot_series(self.series, "elapsed_min",
                                 ["sensor_a", "sensor_b"])
        self.assertEqual(len(ax.lines), 2)
        self.assertEqual([ln.get_label() for ln in ax.lines],
                         ["sensor_a", "sensor_b"])
        self.assertIsNotNone(ax.get_legend())
        np.testing.assert_array_equal(ax.lines[1].get_ydata(),
                                      self.series["sensor_b"])
        plt.close(fig)

    def test_inputs_never_mutated(self):
        snapshot = {k: v.copy() for k, v in self.series.items()}
        plot_series(self.series, "elapsed_min", "sensor_a",
                    y2_name="signal")
        for name, values in self.series.items():
            np.testing.assert_array_equal(values, snapshot[name])
        x, y = resolve_series(self.series, "elapsed_min", "sensor_a")
        x[0] = -999.0  # returned arrays are copies
        self.assertEqual(self.series["elapsed_min"][0],
                         snapshot["elapsed_min"][0])
        self.assertIsNot(y, self.series["sensor_a"])

    # ---- unchanged defaults ------------------------------------------

    def test_defaults_match_existing_widget_conventions(self):
        fig, ax, ax2 = plot_series(self.series, "elapsed_min", "sensor_a")
        self.assertIsNone(ax2)
        fig.canvas.draw()
        self.assertEqual(ax.get_xscale(), "linear")
        self.assertEqual(ax.get_yscale(), "linear")
        # Automatic ranges bracket the data (not clamped to 0).
        self.assertLess(ax.get_xlim()[0], self.series["elapsed_min"].min())
        self.assertGreater(ax.get_xlim()[1], self.series["elapsed_min"].max())
        gridlines = ax.get_xgridlines()
        self.assertTrue(gridlines)
        self.assertTrue(all(gl.get_visible() for gl in gridlines))
        self.assertAlmostEqual(gridlines[0].get_alpha(), 0.3)
        self.assertEqual(ax.get_title(), "")
        plt.close(fig)

    # ---- ranges, scales, labels, ticks, grid --------------------------

    def test_manual_ranges_and_labels(self):
        controls = AxisControls(
            xlim=(0.0, 30.0), ylim=(10.0, 70.0),
            xlabel="Elapsed [min]", ylabel="Reading", title="Synthetic",
        )
        fig, ax, _ = plot_series(self.series, "elapsed_min", "sensor_a",
                                 controls=controls)
        self.assertEqual(ax.get_xlim(), (0.0, 30.0))
        self.assertEqual(ax.get_ylim(), (10.0, 70.0))
        self.assertEqual(ax.get_xlabel(), "Elapsed [min]")
        self.assertEqual(ax.get_ylabel(), "Reading")
        self.assertEqual(ax.get_title(), "Synthetic")
        plt.close(fig)

    def test_partial_ranges(self):
        fig, ax, _ = plot_series(self.series, "elapsed_min", "sensor_a",
                                 controls=AxisControls(xlim=(2.0, None)))
        self.assertEqual(ax.get_xlim()[0], 2.0)
        plt.close(fig)

    def test_log_scales_and_ticks(self):
        controls = AxisControls(
            xscale="log", yscale="log",
            xlim=(1.0, 100.0), ylim=(0.01, 10.0),
            xticks=(1.0, 10.0, 100.0), yticks=(0.01, 0.1, 1.0, 10.0),
        )
        fig, ax, _ = plot_series(self.series, "sample_index", "signal",
                                 controls=controls)
        fig.canvas.draw()
        self.assertEqual(ax.get_xscale(), "log")
        self.assertEqual(ax.get_yscale(), "log")
        self.assertEqual(ax.get_xlim(), (1.0, 100.0))
        self.assertEqual(ax.get_ylim(), (0.01, 10.0))
        np.testing.assert_allclose(ax.get_xticks(), [1.0, 10.0, 100.0])
        np.testing.assert_allclose(ax.get_yticks(), [0.01, 0.1, 1.0, 10.0])
        plt.close(fig)

    def test_grid_off_and_alpha(self):
        fig, ax, _ = plot_series(self.series, "elapsed_min", "sensor_a",
                                 controls=AxisControls(grid=False))
        fig.canvas.draw()
        self.assertFalse(any(gl.get_visible() for gl in ax.get_xgridlines()))
        plt.close(fig)

        fig, ax, _ = plot_series(self.series, "elapsed_min", "sensor_a",
                                 controls=AxisControls(grid_alpha=0.7))
        fig.canvas.draw()
        self.assertAlmostEqual(ax.get_xgridlines()[0].get_alpha(), 0.7)
        plt.close(fig)

    def test_apply_controls_to_existing_axes(self):
        fig, ax = plt.subplots()
        ax.plot(self.series["elapsed_min"], self.series["sensor_a"])
        apply_controls(ax, AxisControls(ylim=(0.0, 100.0), ylabel="Reading"),
                       x_values=self.series["elapsed_min"],
                       y_values=self.series["sensor_a"],
                       x_name="elapsed_min", y_name="sensor_a")
        self.assertEqual(ax.get_ylim(), (0.0, 100.0))
        self.assertEqual(ax.get_ylabel(), "Reading")
        plt.close(fig)

    # ---- secondary (twin) axis ----------------------------------------

    def test_secondary_axis_defaults(self):
        fig, ax, ax2 = plot_series(self.series, "elapsed_min", "sensor_a",
                                   y2_name="signal")
        self.assertIsNotNone(ax2)
        self.assertIs(ax2.get_shared_x_axes().joined(ax, ax2), True)
        np.testing.assert_array_equal(ax2.lines[0].get_ydata(),
                                      self.series["signal"])
        self.assertEqual(ax2.lines[0].get_label(), "signal")
        # Dashed by convention (upstream dual-axis convention).
        self.assertEqual(ax2.lines[0].get_linestyle(), "--")
        self.assertEqual(ax2.get_ylabel(), "signal")
        self.assertEqual(ax2.get_yscale(), "linear")
        legend = ax.get_legend()
        self.assertIsNotNone(legend)
        self.assertEqual([t.get_text() for t in legend.get_texts()],
                         ["sensor_a", "signal"])
        plt.close(fig)

    def test_secondary_axis_controls(self):
        controls = AxisControls(
            y2scale="log", y2lim=(0.01, 10.0),
            y2ticks=(0.01, 0.1, 1.0), y2label="Signal (log)",
        )
        fig, ax, ax2 = plot_series(self.series, "elapsed_min", "sensor_a",
                                   y2_name="signal", controls=controls)
        fig.canvas.draw()
        self.assertEqual(ax2.get_yscale(), "log")
        self.assertEqual(ax2.get_ylim(), (0.01, 10.0))
        np.testing.assert_allclose(ax2.get_yticks(), [0.01, 0.1, 1.0])
        self.assertEqual(ax2.get_ylabel(), "Signal (log)")
        # Primary axis unaffected by secondary controls.
        self.assertEqual(ax.get_yscale(), "linear")
        plt.close(fig)

    def test_apply_secondary_controls_directly(self):
        fig, ax = plt.subplots()
        ax.plot(self.series["elapsed_min"], self.series["sensor_a"])
        ax2 = ax.twinx()
        ax2.plot(self.series["elapsed_min"], self.series["signal"], "--")
        apply_secondary_controls(
            ax2, AxisControls(y2lim=(0.0, 2.0), y2label="S"),
            y2_values=self.series["signal"], y2_name="signal",
        )
        self.assertEqual(ax2.get_ylim(), (0.0, 2.0))
        self.assertEqual(ax2.get_ylabel(), "S")
        plt.close(fig)

    def test_secondary_rejections(self):
        with self.assertRaisesRegex(PresentationError, "non-positive"):
            plot_series(self.series, "elapsed_min", "sensor_a",
                        y2_name="with_negative",
                        controls=AxisControls(y2scale="log"))
        with self.assertRaisesRegex(PresentationError, "Unknown y2 series"):
            plot_series(self.series, "elapsed_min", "sensor_a",
                        y2_name="missing")
        with self.assertRaisesRegex(PresentationError, "single series"):
            plot_series(self.series, "elapsed_min", "sensor_a",
                        y2_name=["signal", "sensor_b"])
        with self.assertRaisesRegex(PresentationError, "y2scale must be one of"):
            AxisControls(y2scale="symlog")
        with self.assertRaisesRegex(PresentationError, "log scale"):
            AxisControls(y2scale="log", y2lim=(0.0, 1.0))

    # ---- explicit rejection of incompatible inputs ---------------------

    def test_unknown_series_rejected(self):
        with self.assertRaisesRegex(PresentationError,
                                    "Unknown x series 'missing_x'"):
            plot_series(self.series, "missing_x", "sensor_a")
        with self.assertRaisesRegex(PresentationError,
                                    "Unknown y series 'missing_y'"):
            plot_series(self.series, "elapsed_min", "missing_y")

    def test_incompatible_lengths_rejected(self):
        bad = {"x": [1.0, 2.0, 3.0], "y": [1.0, 2.0]}
        with self.assertRaisesRegex(PresentationError, "length 3.*length 2"):
            plot_series(bad, "x", "y")
        # PresentationError is a ValueError: existing handlers keep working.
        with self.assertRaises(ValueError):
            resolve_series(bad, "x", "y")

    def test_malformed_series_rejected(self):
        cases = [
            ({"x": [], "y": []}, "non-empty"),
            ({"x": [[1.0, 2.0]], "y": [1.0, 2.0]}, "must be 1-D"),
            ({"x": ["a", "b"], "y": [1.0, 2.0]}, "must be numeric"),
            ({"x": [1.0, float("nan")], "y": [1.0, 2.0]}, "non-finite"),
            ({"x": [1.0, 2.0], "y": [1.0, float("inf")]}, "non-finite"),
            ({"x": 1.0, "y": [1.0]}, "must be 1-D"),
        ]
        for bad_series, match in cases:
            with self.subTest(match=match):
                with self.assertRaisesRegex(PresentationError, match):
                    plot_series(bad_series, "x", "y")

    def test_log_scale_over_non_positive_rejected(self):
        with self.assertRaisesRegex(PresentationError, "log scale requires"):
            plot_series(self.series, "with_zero", "sensor_a",
                        controls=AxisControls(xscale="log"))
        with self.assertRaisesRegex(PresentationError, "log scale requires"):
            plot_series(self.series, "elapsed_min", "with_negative",
                        controls=AxisControls(yscale="log"))
        # The same data on a linear scale is fine and unaltered.
        fig, ax, _ = plot_series(self.series, "elapsed_min", "with_negative")
        np.testing.assert_array_equal(ax.lines[0].get_ydata(),
                                      self.series["with_negative"])
        plt.close(fig)

    def test_invalid_controls_rejected(self):
        cases = [
            ({"xscale": "symlog"}, "xscale must be one of"),
            ({"yscale": "sqrt"}, "yscale must be one of"),
            ({"xscale": "log", "xlim": (0.0, 10.0)}, "log scale"),
            ({"xlim": (10.0, 1.0)}, "low < high"),
            ({"ylim": (5.0, 5.0)}, "low < high"),
            ({"xlim": (0.0, float("inf"))}, "must be finite"),
            ({"xlim": (0.0,)}, r"\(low, high\) pair"),
            ({"xticks": (3.0, 1.0, 2.0)}, "strictly increasing"),
            ({"yticks": (1.0, 1.0)}, "strictly increasing"),
            ({"yscale": "log", "yticks": (0.0, 1.0)}, "log scale"),
            ({"grid_alpha": 1.5}, "grid_alpha"),
            ({"grid": "yes"}, "grid must be"),
        ]
        for kwargs, match in cases:
            with self.subTest(match=match):
                with self.assertRaisesRegex(PresentationError, match):
                    AxisControls(**kwargs)

    def test_rejection_leaves_no_partial_figure(self):
        before = len(plt.get_fignums())
        with self.assertRaises(PresentationError):
            plot_series(self.series, "with_zero", "sensor_a",
                        y2_name="signal",
                        controls=AxisControls(xscale="log"))
        self.assertEqual(len(plt.get_fignums()), before)

    def test_empty_y_selection_rejected(self):
        with self.assertRaisesRegex(PresentationError, "at least one"):
            plot_series(self.series, "elapsed_min", [])

    # ---- synthetic demo -------------------------------------------------

    def test_synthetic_demo_writes_pngs(self):
        import importlib.util
        import tempfile

        demo_path = os.path.join(
            os.path.dirname(os.path.dirname(os.path.dirname(
                os.path.abspath(__file__)))),
            "tools", "plot01_presentation_demo.py",
        )
        spec = importlib.util.spec_from_file_location("plot01_demo", demo_path)
        demo = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(demo)

        data = demo.synthetic_series()
        self.assertEqual(set(data), {"sample_index", "elapsed_min",
                                     "sensor_a", "sensor_b", "signal"})

        with tempfile.TemporaryDirectory() as tmp:
            written = demo.main(tmp)
            self.assertEqual(len(written), 4)
            for path in written:
                self.assertGreater(os.path.getsize(path), 1000)
                with open(path, "rb") as fh:
                    self.assertEqual(fh.read(8), b"\x89PNG\r\n\x1a\n")


if __name__ == "__main__":
    unittest.main()
