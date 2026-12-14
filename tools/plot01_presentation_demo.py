"""PLOT-01 synthetic-data demonstration (non-propulsion).

Shows, with fixed synthetic weather-sensor-style data only:
  1. the horizontal coordinate is selectable between two prepared
     series (``elapsed_min`` vs ``sample_index``) with the vertical
     series chosen independently;
  2. manual ranges, labels, ticks and grid-off controls;
  3. a log x-scale, a log primary y-scale, and an optional dashed
     secondary axis (twinx) with its own log scale, range and label;
  4. PLOT-02 appearance presets (presentation sizing, colorblind-safe
     palette) and validated PNG/SVG/PDF export via ``export_figure``.

No motor/propulsion data, channels, mappings or calculations are used,
and no application preferences or solver integration are involved.

Run headlessly (writes PNGs, never opens a window)::

    python tools/plot01_presentation_demo.py [output_dir]
"""

from __future__ import annotations

import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import matplotlib  # noqa: E402

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from motorlib.presentation import (  # noqa: E402
    AxisControls,
    export_figure,
    plot_series,
)


def synthetic_series():
    """Fixed, deterministic, non-propulsion synthetic series."""
    sample_index = np.arange(1, 61, dtype=float)
    elapsed_min = sample_index * 0.5
    sensor_a = 20.0 + 3.0 * np.sin(sample_index / 6.0) + sample_index * 0.02
    sensor_b = 55.0 + 10.0 * np.cos(sample_index / 9.0)
    signal = np.exp(-sample_index / 25.0) * (1.0 + 0.1 * np.sin(sample_index))
    return {
        "sample_index": sample_index,
        "elapsed_min": elapsed_min,
        "sensor_a": sensor_a,
        "sensor_b": sensor_b,
        "signal": signal,
    }


def main(output_dir=None):
    output_dir = output_dir or os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        "plot01-demo",
    )
    os.makedirs(output_dir, exist_ok=True)
    series = synthetic_series()
    written = []

    def save(fig, name):
        path = os.path.join(output_dir, name)
        fig.savefig(path, dpi=120)
        plt.close(fig)
        written.append(path)
        return path

    # 1. Defaults: selectable x, independent y.
    fig, _ax, _ax2 = plot_series(series, "sample_index", "sensor_a")
    save(fig, "default_sample_index_vs_sensor_a.png")

    # 2. Manual ranges/labels, grid off, two primary series.
    fig, _ax, _ax2 = plot_series(
        series, "elapsed_min", ["sensor_a", "sensor_b"],
        controls=AxisControls(
            xlabel="Elapsed [min]", ylabel="Sensor reading",
            title="Selectable x: elapsed_min (two y series)",
            xlim=(0.0, 30.0), ylim=(10.0, 70.0), grid=False,
        ),
    )
    save(fig, "elapsed_min_two_series.png")

    # 3. Log x-scale with manual range and explicit ticks.
    fig, _ax, _ax2 = plot_series(
        series, "sample_index", "signal",
        controls=AxisControls(
            xscale="log", xlim=(1.0, 60.0),
            xticks=(1.0, 2.0, 5.0, 10.0, 20.0, 50.0),
            xlabel="Sample index (log)", ylabel="Signal",
            title="Log x-scale, manual range and ticks",
        ),
    )
    save(fig, "log_x_signal.png")

    # 4. Secondary axis: log twin with its own range/ticks/label,
    #    primary linear sensor reading on the left.
    fig, _ax, _ax2 = plot_series(
        series, "elapsed_min", "sensor_a", y2_name="signal",
        controls=AxisControls(
            y2scale="log", y2lim=(0.01, 2.0),
            y2ticks=(0.01, 0.1, 1.0), y2label="Signal (log)",
            xlabel="Elapsed [min]", ylabel="Sensor A",
            title="Secondary axis (dashed, log)",
        ),
    )
    save(fig, "secondary_axis_signal.png")

    # 5. PLOT-02 presets: presentation sizing, and the colorblind-safe
    #    palette with a secondary axis.
    fig, _ax, _ax2 = plot_series(
        series, "elapsed_min", ["sensor_a", "sensor_b"],
        preset="presentation",
        controls=AxisControls(title="Preset: presentation"),
    )
    save(fig, "preset_presentation.png")

    fig, _ax, _ax2 = plot_series(
        series, "elapsed_min", "sensor_a", y2_name="signal",
        preset="colorblind",
        controls=AxisControls(
            y2scale="log", y2lim=(0.01, 2.0), y2label="Signal (log)",
            title="Preset: colorblind (secondary axis)",
        ),
    )
    save(fig, "preset_colorblind_secondary.png")

    # 6. PLOT-02 export: same figure to PNG/SVG/PDF via export_figure.
    fig, _ax, _ax2 = plot_series(
        series, "elapsed_min", ["sensor_a", "sensor_b"],
        preset="colorblind",
        controls=AxisControls(title="Exported via export_figure"),
    )
    for fmt, dpi in (("png", 150), ("svg", None), ("pdf", None)):
        written.append(str(export_figure(
            fig, os.path.join(output_dir, f"exported.{fmt}"),
            dpi=dpi, bbox_inches="tight",
        )))
    plt.close(fig)

    for path in written:
        print(f"wrote {path} ({os.path.getsize(path)} bytes)")
    return written


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else None)
