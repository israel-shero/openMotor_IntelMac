"""
presentation.py — Generic, standalone figure presentation controls (PLOT-01)
=============================================================================

A small presentation-only component for already-prepared generic numeric
series: selectable horizontal/vertical series, manual/automatic axis
ranges, linear/log scales, labels/title, ticks, grid, and an optional
secondary (twin) vertical axis. It is the openMotor counterpart of the
standalone SRM 1D PLOT-01 component (israel-shero/srm_1d_Ivan#49); the
two presentation surfaces remain distinct and share only conventions.

Existing-behaviour inventory (why this module exists):

- ``uilib.widgets.graphWidget.GraphWidget.plotData`` already selects
  an x channel and y channel(s) by name, but it reads motor simulation
  results, applies preference-driven units, always turns the grid on,
  sets no y-label, title (except on image export), limits, scales or
  ticks, and has no secondary axis. The other graph widgets
  (burn-rate, propellant-pressure) likewise hard-code labels/grid.
- Upstream reilleya/openMotor#138 / PR #255 adds dual-axis plotting
  for exactly two channels inside ``GraphWidget`` behind a new
  application preference (second series dashed). That app integration
  is upstream's path and is *not* duplicated here; this module
  demonstrates the generic capability in a standalone component over
  plain ``{name: 1-D array}`` series, with no motor-specific channel
  mappings, unit conversion, preferences or solver integration.
- Nothing in the current tree offers manual ranges, log scales, tick
  control, or a generic secondary axis over prepared series.

``plot_series`` below fills exactly that gap. ``GraphWidget`` and the
other presets are untouched, so their defaults are unchanged.

Unsupported cases (explicit errors, never silent value changes):

- Unknown series names, length-mismatched x/y series, empty, scalar,
  multi-dimensional, non-numeric or non-finite (NaN/inf) series.
- Log scale (or log limits/ticks) over zero/negative values or bounds,
  on either the primary or the secondary axis.
- Manual limits that are non-finite or not strictly increasing, and
  tick sequences that are non-finite or not strictly increasing.
- Scales other than ``linear``/``log``/``auto`` (``auto`` means the
  Matplotlib default linear scale, i.e. unchanged behaviour).
  Symlog, categorical and datetime axes are not supported here.
- More than one secondary series, 2-D data, error bars and styling
  beyond label/colour/linewidth are out of scope. Preset appearance
  and image-export policy belong to PLOT-02 (#17), not this component.

Usage::

    from motorlib.presentation import AxisControls, plot_series

    series = {"elapsed_min": [...], "sample_index": [...],
              "sensor_a": [...], "signal": [...]}
    # Selectable horizontal coordinate, independent vertical series:
    fig, ax, ax2 = plot_series(series, "sample_index", "sensor_a")
    # Optional secondary axis with its own scale/range/label:
    fig, ax, ax2 = plot_series(
        series, "elapsed_min", "sensor_a", y2_name="signal",
        controls=AxisControls(yscale="linear", y2scale="log",
                              y2lim=(0.01, 10.0), y2label="Signal"),
    )
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping, Optional, Sequence, Tuple

import numpy as np

try:
    import matplotlib.pyplot as plt

    HAS_MATPLOTLIB = True
except ImportError:  # pragma: no cover - exercised only without mpl
    HAS_MATPLOTLIB = False

__all__ = [
    "AxisControls",
    "HAS_MATPLOTLIB",
    "PresentationError",
    "apply_controls",
    "apply_secondary_controls",
    "plot_series",
    "resolve_series",
]

_VALID_SCALES = ("auto", "linear", "log")
SeriesMap = Mapping[str, Sequence[float]]


class PresentationError(ValueError):
    """Raised when generic series or axis controls are incompatible.

    Subclasses :class:`ValueError` so existing ``except ValueError``
    handlers keep working. The message always names the offending
    series/axis and the rejected values; inputs are never altered.
    """


def _validate_limits(limits, scale, axis_label):
    if limits is None:
        return None
    if not isinstance(limits, (tuple, list)) or len(limits) != 2:
        raise PresentationError(
            f"{axis_label} limits must be a (low, high) pair or None, "
            f"got {limits!r}."
        )
    low, high = limits
    checked = []
    for bound_name, bound in (("low", low), ("high", high)):
        if bound is None:
            checked.append(None)
            continue
        try:
            value = float(bound)
        except (TypeError, ValueError) as exc:
            raise PresentationError(
                f"{axis_label} {bound_name} limit must be numeric or "
                f"None, got {bound!r}."
            ) from exc
        if not np.isfinite(value):
            raise PresentationError(
                f"{axis_label} {bound_name} limit must be finite, "
                f"got {bound!r}."
            )
        if scale == "log" and value <= 0:
            raise PresentationError(
                f"{axis_label} {bound_name} limit must be > 0 for a "
                f"log scale, got {value!r}."
            )
        checked.append(value)
    if checked[0] is not None and checked[1] is not None and not checked[0] < checked[1]:
        raise PresentationError(
            f"{axis_label} limits must satisfy low < high, got "
            f"({checked[0]!r}, {checked[1]!r})."
        )
    return tuple(checked)


def _validate_ticks(ticks, scale, axis_label):
    if ticks is None:
        return None
    try:
        values = tuple(float(t) for t in ticks)
    except (TypeError, ValueError) as exc:
        raise PresentationError(
            f"{axis_label} ticks must be a sequence of numbers, got "
            f"{ticks!r}."
        ) from exc
    for value in values:
        if not np.isfinite(value):
            raise PresentationError(
                f"{axis_label} ticks must be finite, got {values!r}."
            )
        if scale == "log" and value <= 0:
            raise PresentationError(
                f"{axis_label} ticks must be > 0 for a log scale, "
                f"got {values!r}."
            )
    if any(b <= a for a, b in zip(values, values[1:])):
        raise PresentationError(
            f"{axis_label} ticks must be strictly increasing, got "
            f"{values!r}."
        )
    return values


@dataclass(frozen=True)
class AxisControls:
    """Generic axis presentation controls. All defaults preserve the
    behaviour of the existing graph widgets: automatic limits, linear
    scales, grid on (alpha 0.3 by convention shared with the SRM 1D
    standalone component), and Matplotlib's automatic ticks.
    """

    xscale: str = "auto"
    yscale: str = "auto"
    y2scale: str = "auto"
    xlim: Optional[Tuple[Optional[float], Optional[float]]] = None
    ylim: Optional[Tuple[Optional[float], Optional[float]]] = None
    y2lim: Optional[Tuple[Optional[float], Optional[float]]] = None
    xlabel: Optional[str] = None
    ylabel: Optional[str] = None
    y2label: Optional[str] = None
    title: Optional[str] = None
    grid: Optional[bool] = None  # None -> True (existing widget default)
    grid_alpha: float = 0.3
    xticks: Optional[Tuple[float, ...]] = None
    yticks: Optional[Tuple[float, ...]] = None
    y2ticks: Optional[Tuple[float, ...]] = None

    def __post_init__(self):
        for axis_label, scale in (
            ("x", self.xscale),
            ("y", self.yscale),
            ("y2", self.y2scale),
        ):
            if scale not in _VALID_SCALES:
                raise PresentationError(
                    f"{axis_label}scale must be one of {_VALID_SCALES}, "
                    f"got {scale!r}. Supported scales: 'auto'/'linear' "
                    f"(unchanged default) and 'log'."
                )
        if not np.isfinite(float(self.grid_alpha)) or not 0.0 <= float(self.grid_alpha) <= 1.0:
            raise PresentationError(
                f"grid_alpha must be a finite number in [0, 1], got "
                f"{self.grid_alpha!r}."
            )
        object.__setattr__(
            self, "xlim", _validate_limits(self.xlim, self.xscale, "x")
        )
        object.__setattr__(
            self, "ylim", _validate_limits(self.ylim, self.yscale, "y")
        )
        object.__setattr__(
            self, "y2lim", _validate_limits(self.y2lim, self.y2scale, "y2")
        )
        object.__setattr__(
            self, "xticks", _validate_ticks(self.xticks, self.xscale, "x")
        )
        object.__setattr__(
            self, "yticks", _validate_ticks(self.yticks, self.yscale, "y")
        )
        object.__setattr__(
            self, "y2ticks", _validate_ticks(self.y2ticks, self.y2scale, "y2"))
        if self.grid is not None and not isinstance(self.grid, bool):
            raise PresentationError(
                f"grid must be True, False or None, got {self.grid!r}."
            )


def _as_series_array(series, name, role):
    if name not in series:
        available = ", ".join(sorted(str(k) for k in series)) or "<none>"
        raise PresentationError(
            f"Unknown {role} series {name!r}; available series: "
            f"{available}."
        )
    raw = series[name]
    try:
        # copy=True: caller inputs are never mutated or aliased.
        values = np.array(raw, dtype=float, copy=True)
    except (TypeError, ValueError) as exc:
        raise PresentationError(
            f"{role} series {name!r} must be numeric 1-D data: {exc}"
        ) from exc
    if values.ndim != 1:
        raise PresentationError(
            f"{role} series {name!r} must be 1-D, got shape "
            f"{values.shape}."
        )
    if values.size == 0:
        raise PresentationError(
            f"{role} series {name!r} must be non-empty."
        )
    if not np.all(np.isfinite(values)):
        bad = int(np.count_nonzero(~np.isfinite(values)))
        raise PresentationError(
            f"{role} series {name!r} contains {bad} non-finite "
            f"value(s) (NaN/inf); finite prepared series only — "
            f"values are never silently altered."
        )
    return values


def resolve_series(series, x_name, y_name):
    """Validate and return copied ``(x, y)`` float arrays for the named
    series. Raises :class:`PresentationError` on any incompatibility.
    """
    if not isinstance(series, Mapping):
        raise PresentationError(
            f"series must be a mapping of name -> 1-D numeric data, "
            f"got {type(series).__name__}."
        )
    x = _as_series_array(series, x_name, "x")
    y = _as_series_array(series, y_name, "y")
    if x.shape != y.shape:
        raise PresentationError(
            f"Incompatible series: x series {x_name!r} has length "
            f"{x.size} but y series {y_name!r} has length {y.size}; "
            f"both must have the same length."
        )
    return x, y


def _check_log_values(values, scale, axis_label, series_name):
    if scale == "log" and np.any(values <= 0):
        count = int(np.count_nonzero(values <= 0))
        raise PresentationError(
            f"{axis_label} series {series_name!r} contains {count} "
            f"non-positive value(s); a log scale requires all values "
            f"> 0. Values are never silently altered — choose a "
            f"linear scale or prepare positive data."
        )


def apply_controls(ax, controls=None, *, x_values=None, y_values=None,
                   x_name=None, y_name=None):
    """Apply an :class:`AxisControls` to an existing primary Axes.

    ``x_values``/``y_values`` are the plotted arrays, used only to
    validate log scales explicitly; pass ``x_name``/``y_name`` for
    clearer error messages. ``y_values`` may be one array or a
    sequence of arrays. Returns the Axes.
    """
    if controls is None:
        controls = AxisControls()
    if x_values is not None:
        _check_log_values(
            np.asarray(x_values, dtype=float), controls.xscale, "x",
            x_name if x_name is not None else "<x>",
        )
    if y_values is not None:
        if isinstance(y_values, np.ndarray) or not isinstance(
            y_values, (list, tuple)
        ):
            y_list = [y_values]
        else:
            y_list = list(y_values)
        for y in y_list:
            _check_log_values(
                np.asarray(y, dtype=float), controls.yscale, "y",
                y_name if y_name is not None else "<y>",
            )

    if controls.xscale != "auto":
        ax.set_xscale(controls.xscale)
    if controls.yscale != "auto":
        ax.set_yscale(controls.yscale)
    if controls.xticks is not None:
        ax.set_xticks(controls.xticks)
    if controls.yticks is not None:
        ax.set_yticks(controls.yticks)
    if controls.xlim is not None:
        ax.set_xlim(left=controls.xlim[0], right=controls.xlim[1])
    if controls.ylim is not None:
        ax.set_ylim(bottom=controls.ylim[0], top=controls.ylim[1])
    if controls.xlabel is not None:
        ax.set_xlabel(controls.xlabel)
    if controls.ylabel is not None:
        ax.set_ylabel(controls.ylabel)
    if controls.title is not None:
        ax.set_title(controls.title)
    grid = True if controls.grid is None else controls.grid
    if grid:
        ax.grid(True, alpha=float(controls.grid_alpha))
    else:
        # Passing alpha with False would re-enable the grid in
        # Matplotlib ("line properties are supplied"), so omit it.
        ax.grid(False)
    return ax


def apply_secondary_controls(ax2, controls=None, *, y2_values=None,
                             y2_name=None):
    """Apply secondary-axis controls (``y2scale``/``y2lim``/``y2label``/
    ``y2ticks``) to a twin Axes created with ``ax.twinx()``. The grid
    is a primary-axis property and is not re-applied here. Returns ax2.
    """
    if controls is None:
        controls = AxisControls()
    if y2_values is not None:
        _check_log_values(
            np.asarray(y2_values, dtype=float), controls.y2scale, "y2",
            y2_name if y2_name is not None else "<y2>",
        )
    if controls.y2scale != "auto":
        ax2.set_yscale(controls.y2scale)
    if controls.y2ticks is not None:
        ax2.set_yticks(controls.y2ticks)
    if controls.y2lim is not None:
        ax2.set_ylim(bottom=controls.y2lim[0], top=controls.y2lim[1])
    if controls.y2label is not None:
        ax2.set_ylabel(controls.y2label)
    return ax2


def plot_series(series, x_name, y_name, *, y2_name=None, controls=None,
                ax=None, label=None, y2_label=None, color=None,
                linewidth=None, y2_color=None, y2_linewidth=None,
                save_path=None):
    """Plot prepared generic series ``y_name`` vs ``x_name``, optionally
    with one secondary series ``y2_name`` on a twin axis.

    Parameters
    ----------
    series : mapping of str -> 1-D numeric sequence
        Already-prepared data. Never mutated.
    x_name, y_name : str or sequence of str
        Horizontal series name and primary vertical series name(s).
        Multiple y series are overlaid on the primary Axes.
    y2_name : str, optional
        Single secondary series plotted (dashed by convention, as in
        upstream dual-axis work) on ``ax.twinx()``.
    controls : AxisControls, optional
        Defaults preserve existing widget behaviour (linear, automatic
        limits/ticks, grid on alpha 0.3, labels from series names).
    ax : matplotlib Axes, optional
        Draw here instead of creating a figure. The twin axis, if
        requested, is created from this Axes.
    label, y2_label : str or mapping, optional
        Legend label(s) for the primary / secondary series; series
        names are used for secondary and multi-series primary plots.
    color, linewidth, y2_color, y2_linewidth : optional
        Line styling for the primary / secondary series.
    save_path : str, optional
        Save the figure to this path (parent directories created).

    Returns
    -------
    (fig, ax, ax2) where ``ax2`` is the twin Axes or ``None`` when no
    secondary series was requested. Raises :class:`PresentationError`
    (a ``ValueError``) before drawing anything when inputs/controls
    are incompatible.
    """
    if not HAS_MATPLOTLIB:  # pragma: no cover - without matplotlib
        raise PresentationError(
            "matplotlib is not available — cannot plot generic series."
        )
    if isinstance(y_name, str):
        y_names = [y_name]
        single_y = True
    else:
        y_names = list(y_name)
        single_y = False
    if not y_names:
        raise PresentationError("y_name must name at least one series.")
    if y2_name is not None and not isinstance(y2_name, str):
        raise PresentationError(
            f"y2_name must be a single series name or None, got "
            f"{y2_name!r}; only one secondary series is supported."
        )

    if controls is None:
        controls = AxisControls()

    # Validate everything before creating/drawing on any Axes, so a
    # rejected call leaves no partial figure behind.
    x, _ = resolve_series(series, x_name, y_names[0])
    y_arrays = []
    for name in y_names:
        _, y = resolve_series(series, x_name, name)
        y_arrays.append(y)
    y2_array = None
    if y2_name is not None:
        y2_array = _as_series_array(series, y2_name, "y2")
        if y2_array.shape != x.shape:
            raise PresentationError(
                f"Incompatible series: x series {x_name!r} has length "
                f"{x.size} but y2 series {y2_name!r} has length "
                f"{y2_array.size}; both must have the same length."
            )
    _check_log_values(x, controls.xscale, "x", x_name)
    for name, y in zip(y_names, y_arrays):
        _check_log_values(y, controls.yscale, "y", name)
    if y2_array is not None:
        _check_log_values(y2_array, controls.y2scale, "y2", y2_name)

    own_fig = ax is None
    if own_fig:
        fig, ax = plt.subplots()
    else:
        fig = ax.get_figure()

    labels = {}
    if isinstance(label, Mapping):
        labels = dict(label)
    for i, (name, y) in enumerate(zip(y_names, y_arrays)):
        line_label = labels.get(name)
        if line_label is None and (not single_y or y2_name is not None):
            # Multi-series plots, and plots with a secondary series
            # (combined legend), label lines by series name.
            line_label = name
        if line_label is None and label and not isinstance(label, Mapping):
            line_label = label
        kwargs = {}
        if line_label is not None:
            kwargs["label"] = line_label
        if color is not None:
            if single_y:
                kwargs["color"] = color
            elif isinstance(color, Sequence) and not isinstance(color, str):
                kwargs["color"] = list(color)[i]
            else:
                kwargs["color"] = color
        if linewidth is not None:
            kwargs["linewidth"] = linewidth
        ax.plot(x, y, **kwargs)

    ax2 = None
    handles = list(ax.get_legend_handles_labels()[0])
    legend_labels = list(ax.get_legend_handles_labels()[1])
    if y2_array is not None:
        ax2 = ax.twinx()
        y2_kwargs = {"linestyle": "--", "label": y2_label or y2_name}
        if y2_color is not None:
            y2_kwargs["color"] = y2_color
        if y2_linewidth is not None:
            y2_kwargs["linewidth"] = y2_linewidth
        ax2.plot(x, y2_array, **y2_kwargs)
        handles.extend(ax2.get_legend_handles_labels()[0])
        legend_labels.extend(ax2.get_legend_handles_labels()[1])

    if not single_y or ax2 is not None:
        # Draw on the primary Axes; include twin handles when present.
        ax.legend(handles, legend_labels, loc="best")

    # Labels default to the series names (existing widget behaviour:
    # x-label is the horizontal coordinate; the y-label follows the
    # single primary series, and stays empty for overlays unless set).
    effective = controls
    if effective.xlabel is None or effective.ylabel is None:
        effective = AxisControls(
            xscale=controls.xscale, yscale=controls.yscale,
            y2scale=controls.y2scale,
            xlim=controls.xlim, ylim=controls.ylim, y2lim=controls.y2lim,
            xlabel=controls.xlabel if controls.xlabel is not None else str(x_name),
            ylabel=controls.ylabel if controls.ylabel is not None else (
                str(y_names[0]) if single_y else ""
            ),
            y2label=controls.y2label,
            title=controls.title, grid=controls.grid,
            grid_alpha=controls.grid_alpha,
            xticks=controls.xticks, yticks=controls.yticks,
            y2ticks=controls.y2ticks,
        )
    apply_controls(ax, effective, x_values=x, y_values=y_arrays,
                   x_name=str(x_name),
                   y_name=str(y_names[0]) if single_y else "<y series>")
    if ax2 is not None:
        if effective.y2label is None:
            effective = AxisControls(
                xscale=effective.xscale, yscale=effective.yscale,
                y2scale=effective.y2scale,
                xlim=effective.xlim, ylim=effective.ylim,
                y2lim=effective.y2lim,
                xlabel=effective.xlabel, ylabel=effective.ylabel,
                y2label=str(y2_name),
                title=effective.title, grid=effective.grid,
                grid_alpha=effective.grid_alpha,
                xticks=effective.xticks, yticks=effective.yticks,
                y2ticks=effective.y2ticks,
            )
        apply_secondary_controls(ax2, effective, y2_values=y2_array,
                                 y2_name=str(y2_name))

    if own_fig:
        fig.tight_layout()
    if save_path:
        path = str(save_path)
        parent = path.rsplit("/", 1)[0] if "/" in path else ""
        if parent:
            import os

            os.makedirs(parent, exist_ok=True)
        fig.savefig(path)
    return fig, ax, ax2
