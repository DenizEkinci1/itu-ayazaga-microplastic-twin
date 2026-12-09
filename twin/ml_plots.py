"""Figures of the Maslak model report (presentation only: layout values are not model constants)."""
from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from twin import field, params  # noqa: E402


def normalised(curve: np.ndarray, grid: np.ndarray, ref: float) -> np.ndarray:
    return curve / np.interp(ref, grid, curve)


def responses(curves: dict, phys: dict, out: Path) -> None:
    ref_u, ref_s = params.get("ml.response_ref_wind_ms"), params.get("ml.response_ref_stability")
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.2))
    for ax, key, grid_key, ref, xlabel in (
            (axes[0], "wind", "wind_grid", ref_u, "Wind speed at 10 m (m/s)"),
            (axes[1], "stability", "stability_grid", ref_s, "Pasquill stability index (A=0 … F=5)")):
        for target, c in curves.items():
            g = np.asarray(c[f"{key}_grid"])
            ax.plot(g, normalised(np.asarray(c[f"{key}_pd"]), g, ref), label=f"{target}, gradient boosting (data)")
        g = np.asarray(phys[grid_key], float)
        ax.plot(g, normalised(np.asarray(phys[f"{key}_local"]), g, ref), "k--",
                label="Field model, local sources (physics)")
        ax.plot(g, normalised(np.asarray(phys[f"{key}_total"]), g, ref), "k:",
                label="Field model, incl. background (physics)")
        ax.axhline(1, color="0.8", lw=0.8)
        ax.set_xlabel(xlabel)
        ax.set_ylabel("Response relative to reference")
    axes[1].set_xticks(range(len(field.STABILITY)), list(field.STABILITY))
    axes[0].legend(fontsize=8)
    fig.suptitle("Wind and stability response: Maslak data model vs physical field model", fontsize=11)
    fig.tight_layout()
    fig.savefig(out / "response_wind_stability.png", dpi=150)
    plt.close(fig)


def importance(imp: dict, out: Path) -> None:
    fig, axes = plt.subplots(1, len(imp), figsize=(5.5 * len(imp), 5))
    for ax, (target, d) in zip(np.atleast_1d(axes), imp.items()):
        s = pd.Series(d["mean"]).sort_values()
        ax.barh(s.index, s.to_numpy(), xerr=pd.Series(d["std"])[s.index].to_numpy(), color="#4c78a8")
        ax.set_title(f"{target}: permutation importance (2024)", fontsize=10)
        ax.set_xlabel("Drop in R²")
    fig.tight_layout()
    fig.savefig(out / "permutation_importance.png", dpi=150)
    plt.close(fig)


def predictions(preds: dict, model_names: tuple, out: Path) -> None:
    fig, axes = plt.subplots(len(preds), 1, figsize=(12, 3.2 * len(preds)))
    for ax, (target, p) in zip(np.atleast_1d(axes), preds.items()):
        d = p.resample("D").mean()
        ax.plot(d.index, d["observed"], color="k", lw=1, label="Observed")
        for name in model_names:
            ax.plot(d.index, d[name], lw=0.9, label=name.replace("_", " "))
        ax.set_ylabel(f"{target} (µg/m³), daily mean")
        ax.legend(fontsize=8, ncol=4)
    axes[0].set_title("İBB Maslak station, 2024 test year (models trained on 2023)", fontsize=10)
    fig.tight_layout()
    fig.savefig(out / "test_2024_daily.png", dpi=150)
    plt.close(fig)


def calibration(curves: dict, year: int, out: Path) -> None:
    """Twin calibration: NO2 data curves vs literature and calibrated field-model curves (validation year)."""
    ref_u, ref_s = params.get("ml.response_ref_wind_ms"), params.get("ml.response_ref_stability")
    d = curves["data"]
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.2))
    for i, (ax, key, ref, xlabel) in enumerate((
            (axes[0], "wind", ref_u, "Wind speed at 10 m (m/s)"),
            (axes[1], "stability", ref_s, "Pasquill stability index (A=0 … F=5)"))):
        g = np.asarray(d[f"{key}_grid"])
        ax.plot(g, normalised(np.asarray(d[key]), g, ref), color="tab:orange", label=f"NO2 data ({year})")
        ax.plot(g, curves["literature"][i], "k:", label="Field model, literature (s = 1)")
        ax.plot(g, curves["calibrated"][i], "k--", label="Field model, calibrated")
        ax.axhline(1, color="0.8", lw=0.8)
        ax.set_xlabel(xlabel)
        ax.set_ylabel("Response relative to reference")
    axes[1].set_xticks(range(len(field.STABILITY)), list(field.STABILITY))
    axes[0].legend(fontsize=9)
    fig.suptitle(f"Twin calibration at İBB Maslak: validation year {year}")
    fig.tight_layout()
    fig.savefig(out / "calibration.png", dpi=150)
    plt.close(fig)
