"""Графики CatBoost в единой палитре интерфейса Gas Pipeline."""

from __future__ import annotations

import numpy as np
import pandas as pd
from matplotlib.figure import Figure
from matplotlib.ticker import FuncFormatter

from .theme import Palette

BLUE = Palette.ACCENT
ORANGE = Palette.KPI_ORANGE
RED = Palette.KPI_RED
GREEN = "#73A889"
PURPLE = Palette.KPI_PURPLE
GRID = Palette.BORDER


FEATURE_LABELS = {
    "volume_2022": "Суммарный объём 2022",
    "n_anom_2022": "Количество аномалий 2022",
    "max_depth_2022": "Максимальная глубина 2022",
    "mean_depth_2022": "Средняя глубина 2022",
    "total_area_2022": "Суммарная площадь 2022",
    "mean_area_per_anom_2022": "Средняя площадь аномалии",
    "wall_thickness_mm": "Толщина стенки",
    "diameter_mm": "Диаметр трубы",
    "distance_m": "Положение вдоль трассы",
    "std_depth_2022": "Разброс глубины 2022",
    "mean_volume_per_anom": "Средний объём аномалии",
}


def _base_figure(figsize=(12, 6), dpi=100):
    fig = Figure(figsize=figsize, dpi=dpi, facecolor=Palette.BG, constrained_layout=True)
    return fig


def _style_axis(ax, title: str, xlabel: str | None = None, ylabel: str | None = None):
    ax.set_facecolor(Palette.PANEL)
    ax.set_title(title, fontsize=13, fontweight="bold", color=Palette.TEXT, pad=12)
    if xlabel:
        ax.set_xlabel(xlabel, fontsize=10, color=Palette.TEXT_DIM)
    if ylabel:
        ax.set_ylabel(ylabel, fontsize=10, color=Palette.TEXT_DIM)
    ax.tick_params(colors=Palette.TEXT_DIM, labelsize=9)
    ax.grid(True, color=GRID, linestyle="--", linewidth=0.65, alpha=0.7)
    ax.set_axisbelow(True)
    for spine in ax.spines.values():
        spine.set_color(Palette.BORDER)
    ax.xaxis.label.set_color(Palette.TEXT_DIM)
    ax.yaxis.label.set_color(Palette.TEXT_DIM)


def _style_legend(ax, **kwargs):
    legend = ax.legend(
        fontsize=9,
        frameon=True,
        facecolor=Palette.PANEL_ALT,
        edgecolor=Palette.BORDER,
        labelcolor=Palette.TEXT,
        **kwargs,
    )
    if legend:
        for text in legend.get_texts():
            text.set_color(Palette.TEXT)
    return legend


def _symlog(ax, values, linthresh=1e-7):
    """Symlog keeps negative raw CatBoost outputs visible instead of hiding them."""
    ax.set_yscale("symlog", linthresh=linthresh, linscale=1.0)


def _scientific_axis(ax):
    ax.yaxis.set_major_formatter(FuncFormatter(lambda value, _: f"{value:.0e}"))


def pipe_distribution_figure(forecast: pd.DataFrame) -> Figure:
    fig = _base_figure((12, 4.8))
    ax = fig.add_subplot(111)
    distance = pd.to_numeric(forecast["Расстояние, м"], errors="coerce").dropna()
    bins = np.arange(0, max(5000, np.ceil(distance.max() / 5000) * 5000 + 5000), 5000)
    ax.hist(distance, bins=bins, color=BLUE, alpha=0.86, edgecolor=Palette.BG, linewidth=0.6)
    _style_axis(ax, "Распределение труб вдоль участка 572–714 км", "Расстояние вдоль трассы, м", "Количество труб")
    return fig



def historical_2022_2025_figure(history: pd.DataFrame) -> Figure:
    """Фактические профили суммарного объёма коррозии по обследованиям 2022 и 2025 гг."""
    data = history.sort_values("Расстояние, м").copy()
    x = data["Расстояние, м"].to_numpy(dtype=float)
    y22 = data["Объём 2022, м³"].to_numpy(dtype=float)
    y25 = data["Объём 2025, м³"].to_numpy(dtype=float)
    smooth22 = pd.Series(y22).rolling(25, center=True, min_periods=1).mean().to_numpy()
    smooth25 = pd.Series(y25).rolling(25, center=True, min_periods=1).mean().to_numpy()

    fig = _base_figure((13, 7.2))
    ax_top, ax_bottom = fig.subplots(2, 1, sharex=True)
    ax_top.plot(x, y22, color=BLUE, linewidth=0.65, alpha=0.72, label="Факт 2022")
    ax_top.plot(x, y25, color=ORANGE, linewidth=0.65, alpha=0.72, label="Факт 2025")
    ax_top.fill_between(x, 0, y22, color=BLUE, alpha=0.07)
    ax_top.fill_between(x, 0, y25, color=ORANGE, alpha=0.07)
    _symlog(ax_top, np.concatenate([y22, y25]))
    _scientific_axis(ax_top)
    _style_axis(ax_top, "Фактический суммарный объём коррозии: ВТД 2022 и 2025", ylabel="Объём, м³ (symlog)")
    _style_legend(ax_top, loc="upper right")

    ax_bottom.plot(x, smooth22, color=BLUE, linewidth=1.7, label="2022, скользящее среднее 25 труб")
    ax_bottom.plot(x, smooth25, color=ORANGE, linewidth=1.7, label="2025, скользящее среднее 25 труб")
    _style_axis(ax_bottom, "Сглаженное сравнение фактических обследований", "Расстояние вдоль трассы, м", "Объём, м³")
    _style_legend(ax_bottom, loc="upper right")
    return fig


def historical_totals_figure(history: pd.DataFrame) -> Figure:
    """Сравнивает суммарные фактические потери металла в выборке между 2022 и 2025 гг."""
    totals = [
        float(history["Объём 2022, м³"].sum()),
        float(history["Объём 2025, м³"].sum()),
    ]
    fig = _base_figure((8.5, 4.8))
    ax = fig.add_subplot(111)
    bars = ax.bar(["2022", "2025"], totals, color=[BLUE, ORANGE], width=0.55)
    _style_axis(ax, "Суммарный объём коррозионных потерь в выборке", ylabel="Объём, м³")
    for bar, value in zip(bars, totals):
        ax.text(bar.get_x() + bar.get_width() / 2, bar.get_height(), f"{value:.3e} м³",
                ha="center", va="bottom", fontsize=9, color=Palette.TEXT)
    return fig

def forecast_2028_figure(forecast: pd.DataFrame) -> Figure:
    """Аналог forecast_2028.png из репозитория Алексея: raw + rolling mean."""
    data = forecast.sort_values("Расстояние, м").copy()
    x = data["Расстояние, м"].to_numpy(dtype=float)
    y = data["Прогноз объёма 2028, м³"].to_numpy(dtype=float)
    smooth = pd.Series(y).rolling(25, center=True, min_periods=1).mean().to_numpy()

    fig = _base_figure((13, 7.2))
    ax_top, ax_bottom = fig.subplots(2, 1, sharex=True)
    ax_top.plot(x, y, color=ORANGE, linewidth=0.8, alpha=0.85, label="Прогноз 2028")
    ax_top.fill_between(x, 0, y, color=ORANGE, alpha=0.18)
    _symlog(ax_top, y)
    _scientific_axis(ax_top)
    _style_axis(ax_top, "Прогноз суммарного объёма коррозии на 2028 год", ylabel="Объём, м³ (symlog)")
    _style_legend(ax_top, loc="upper right")

    ax_bottom.plot(x, smooth, color=ORANGE, linewidth=1.7, label="Скользящее среднее, 25 труб")
    ax_bottom.fill_between(x, 0, smooth, color=ORANGE, alpha=0.12)
    _style_axis(ax_bottom, "Сглаженный прогноз", "Расстояние вдоль трассы, м", "Объём, м³")
    _style_legend(ax_bottom, loc="upper right")
    return fig


def compare_2025_2028_figure(forecast: pd.DataFrame) -> Figure:
    """Аналог compare_2025_vs_2028.png из репозитория Алексея."""
    data = forecast.sort_values("Расстояние, м").copy()
    x = data["Расстояние, м"].to_numpy(dtype=float)
    actual = data["Объём 2025, м³"].to_numpy(dtype=float)
    predicted = data["Прогноз объёма 2028, м³"].to_numpy(dtype=float)
    actual_smooth = pd.Series(actual).rolling(25, center=True, min_periods=1).mean().to_numpy()
    predicted_smooth = pd.Series(predicted).rolling(25, center=True, min_periods=1).mean().to_numpy()

    fig = _base_figure((13, 7.2))
    ax_top, ax_bottom = fig.subplots(2, 1, sharex=True)
    ax_top.plot(x, actual, color=BLUE, linewidth=0.7, alpha=0.75, label="Факт 2025")
    ax_top.plot(x, predicted, color=ORANGE, linewidth=0.7, alpha=0.75, label="Прогноз 2028")
    ax_top.fill_between(x, 0, actual, color=BLUE, alpha=0.10)
    ax_top.fill_between(x, 0, predicted, color=ORANGE, alpha=0.10)
    _symlog(ax_top, np.concatenate([actual, predicted]))
    _scientific_axis(ax_top)
    _style_axis(ax_top, "Фактический объём 2025 и прогноз на 2028 год", ylabel="Объём, м³ (symlog)")
    _style_legend(ax_top, loc="upper right")

    ax_bottom.plot(x, actual_smooth, color=BLUE, linewidth=1.7, label="2025, окно 25 труб")
    ax_bottom.plot(x, predicted_smooth, color=ORANGE, linewidth=1.7, label="2028, окно 25 труб")
    _style_axis(ax_bottom, "Сравнение сглаженных профилей", "Расстояние вдоль трассы, м", "Объём, м³")
    _style_legend(ax_bottom, loc="upper right")
    return fig


def model_accuracy_figure(validation: pd.DataFrame, metrics: dict) -> Figure:
    """Понятная диагностика точности OOF-прогноза: факт/прогноз и остатки."""
    data = validation.copy()
    actual = data["volume_2025"].to_numpy(dtype=float) * 1_000_000.0
    predicted = data["volume_2025_pred"].to_numpy(dtype=float) * 1_000_000.0
    baseline = data["volume_2022"].to_numpy(dtype=float) * 1_000_000.0
    residual = predicted - actual

    finite = np.isfinite(actual) & np.isfinite(predicted) & np.isfinite(baseline)
    actual, predicted, baseline, residual = (
        arr[finite] for arr in (actual, predicted, baseline, residual)
    )
    if not len(actual):
        fig = _base_figure((12.5, 6.5))
        ax = fig.add_subplot(111)
        ax.text(0.5, 0.5, "Нет данных для проверки точности", ha="center", va="center",
                color=Palette.TEXT_DIM, transform=ax.transAxes)
        _style_axis(ax, "Точность модели")
        return fig

    x_low = max(0.0, float(np.min(actual)) * 0.8)
    x_high = float(np.max(actual)) * 1.04
    y_low = float(min(np.min(predicted), np.min(baseline)))
    y_high = float(max(np.max(predicted), np.max(baseline)))
    x_pad = max((x_high - x_low) * 0.02, 1e-6)
    y_pad = max((y_high - y_low) * 0.03, 1e-6)

    fig = _base_figure((13.5, 7.0))
    fig.set_layout_engine(None)
    ax_scatter, ax_residual = fig.subplots(1, 2, gridspec_kw={"width_ratios": [1.12, 0.88]})

    ax_scatter.scatter(actual, baseline, s=12, alpha=0.25, color=BLUE,
                       edgecolors="none", label="База: объём 2022 = прогноз 2025")
    ax_scatter.scatter(actual, predicted, s=15, alpha=0.46, color=ORANGE,
                       edgecolors="none", label="CatBoost OOF")
    line_low = max(x_low, y_low - y_pad)
    line_high = min(x_high, y_high + y_pad)
    ax_scatter.plot([line_low, line_high], [line_low, line_high],
                    linestyle="--", linewidth=1.5, color=RED, label="Идеальное совпадение")
    # Сжатие хвостов оставляет выбросы видимыми, но не сплющивает основную массу труб.
    ax_scatter.set_xscale("symlog", linthresh=10, linscale=1.0)
    ax_scatter.set_yscale("symlog", linthresh=10, linscale=1.0)
    ax_scatter.set_xlim(max(0.0, x_low - x_pad), x_high + x_pad)
    ax_scatter.set_ylim(y_low - y_pad, y_high + y_pad)
    _style_axis(ax_scatter, "Фактический объём 2025 и прогноз", "Факт, см³", "Прогноз, см³")
    _style_legend(ax_scatter, loc="upper left")

    ax_residual.scatter(actual, residual, s=14, alpha=0.42, color=PURPLE, edgecolors="none")
    ax_residual.axhline(0, color=RED, linestyle="--", linewidth=1.4, label="Нулевая ошибка")
    median_residual = float(np.median(residual))
    ax_residual.axhline(median_residual, color=GREEN, linestyle=":", linewidth=1.3,
                        label=f"Медиана ошибки: {median_residual:+.1f} см³")
    ax_residual.set_xscale("symlog", linthresh=10, linscale=1.0)
    ax_residual.set_yscale("symlog", linthresh=10, linscale=1.0)
    ax_residual.set_xlim(max(0.0, float(np.min(actual)) * 0.8), float(np.max(actual)) * 1.04)
    _style_axis(ax_residual, "Остатки CatBoost", "Фактический объём 2025, см³ (symlog)", "Прогноз − факт, см³ (symlog)")
    _style_legend(ax_residual, loc="upper right")

    cat = metrics["catboost_oof"]
    base = metrics["baseline_2022_oof"]
    comparison_note = (
        "На этой выборке базовый прогноз точнее по MAE и RMSE"
        if base["mae"] < cat["mae"] and base["rmse"] < cat["rmse"]
        else "Сравнение с базовым прогнозом приведено ниже"
    )
    summary = (
        f"OOF-проверка: {len(actual):,} труб\n"
        f"CatBoost: MAE {cat['mae'] * 1e6:.1f} см³ · RMSE {cat['rmse'] * 1e6:.1f} см³ · R² {cat['r2']:.3f}\n"
        f"База: MAE {base['mae'] * 1e6:.1f} см³ · RMSE {base['rmse'] * 1e6:.1f} см³ · R² {base['r2']:.3f}\n"
        f"{comparison_note}"
    )
    fig.text(0.5, 0.025, summary, ha="center", va="bottom", fontsize=9,
             color=Palette.TEXT, bbox={"boxstyle": "round,pad=0.45", "facecolor": Palette.PANEL_ALT,
                                      "edgecolor": Palette.BORDER, "alpha": 0.95})
    fig.subplots_adjust(left=0.075, right=0.985, top=0.92, bottom=0.21, wspace=0.28)
    return fig


def oof_readable_figure(validation: pd.DataFrame) -> Figure:
    """Аналог pred_vs_actual_readable.png: верхний raw profile, нижний smooth."""
    data = validation.sort_values("distance_m").reset_index(drop=True).copy()
    x = data["distance_m"].to_numpy(dtype=float)
    actual = data["volume_2025"].to_numpy(dtype=float)
    predicted = data["volume_2025_pred"].to_numpy(dtype=float)
    actual_smooth = pd.Series(actual).rolling(20, center=True, min_periods=1).mean().to_numpy()
    predicted_smooth = pd.Series(predicted).rolling(20, center=True, min_periods=1).mean().to_numpy()

    fig = _base_figure((13, 7.2))
    ax_top, ax_bottom = fig.subplots(2, 1, sharex=True)
    ax_top.plot(x, actual, color=BLUE, linewidth=0.6, alpha=0.75, label="Факт 2025")
    ax_top.plot(x, predicted, color=ORANGE, linewidth=0.6, alpha=0.75, label="Прогноз CatBoost")
    ax_top.fill_between(x, 0, actual, color=BLUE, alpha=0.08)
    ax_top.fill_between(x, 0, predicted, color=ORANGE, alpha=0.08)
    _symlog(ax_top, np.concatenate([actual, predicted]))
    _scientific_axis(ax_top)
    _style_axis(ax_top, "Фактический объём и OOF-прогноз по трассе", ylabel="Объём, м³ (symlog)")
    _style_legend(ax_top, loc="upper right")

    ax_bottom.plot(x, actual_smooth, color=BLUE, linewidth=1.6, label="Факт, окно 20 труб")
    ax_bottom.plot(x, predicted_smooth, color=ORANGE, linewidth=1.6, label="Прогноз, окно 20 труб")
    _style_axis(ax_bottom, "Сглаженные значения", "Расстояние вдоль трассы, м", "Объём, м³")
    _style_legend(ax_bottom, loc="upper right")
    return fig


def oof_strips_figure(validation: pd.DataFrame) -> Figure:
    """Аналог pred_vs_actual_strips.png: профиль факта и прогноза по длине трассы."""
    data = validation.sort_values("distance_m").reset_index(drop=True).copy()
    x = data["distance_m"].to_numpy(dtype=float)
    actual = data["volume_2025"].to_numpy(dtype=float)
    predicted = data["volume_2025_pred"].to_numpy(dtype=float)

    fig = _base_figure((13, 4.7))
    ax = fig.add_subplot(111)
    ax.plot(x, actual, color=BLUE, linewidth=0.7, alpha=0.78, label="Фактический volume_2025")
    ax.plot(x, predicted, color=ORANGE, linewidth=0.7, alpha=0.78, label="Прогноз CatBoost")
    ax.fill_between(x, 0, actual, color=BLUE, alpha=0.08)
    ax.fill_between(x, 0, predicted, color=ORANGE, alpha=0.08)
    _style_axis(ax, "Факт и прогноз вдоль трубопровода", "Расстояние вдоль трассы, м", "Объём коррозии, м³")
    _style_legend(ax, loc="upper right")
    return fig


def feature_importance_figure(importance: pd.DataFrame) -> Figure:
    data = importance.sort_values("Важность, %", ascending=True).copy()
    labels = data["Признак"].map(FEATURE_LABELS).fillna(data["Признак"])
    fig = _base_figure((9.5, 6.5))
    ax = fig.add_subplot(111)
    ax.barh(labels, data["Важность, %"], color=GREEN, alpha=0.9)
    ax.set_xlim(left=0)
    _style_axis(ax, "Важность признаков сохранённой CatBoost-модели", "Важность, %")
    for value, bar in zip(data["Важность, %"], ax.patches):
        ax.text(value + max(data["Важность, %"].max() * 0.008, 0.05),
                bar.get_y() + bar.get_height() / 2,
                f"{value:.2f}%", va="center", ha="left", fontsize=7, color=Palette.TEXT_DIM)
    return fig


def validation_metrics_figure(metrics: dict, fold_metrics: pd.DataFrame) -> Figure:
    fig = _base_figure((12.5, 6.4))
    ax1, ax2 = fig.subplots(1, 2)
    cat = metrics["catboost_oof"]
    base = metrics["baseline_2022_oof"]
    labels = ["MAE", "RMSE"]
    x = np.arange(2)
    width = 0.34
    bars_a = ax1.bar(x - width / 2, [cat["mae"], cat["rmse"]], width,
                     color=ORANGE, label="CatBoost")
    bars_b = ax1.bar(x + width / 2, [base["mae"], base["rmse"]], width,
                     color=BLUE, label="База 2022 = 2025")
    ax1.set_yscale("log")
    ax1.set_xticks(x, labels)
    _style_axis(ax1, "Ошибка модели и базового прогноза", ylabel="Ошибка, м³ (log)")
    _style_legend(ax1, loc="upper right")
    for bars in (bars_a, bars_b):
        for bar in bars:
            ax1.text(bar.get_x() + bar.get_width() / 2, bar.get_height() * 1.08,
                     f"{bar.get_height():.2e}", ha="center", va="bottom", fontsize=7, color=Palette.TEXT)

    folds = fold_metrics["Фолд"].astype(int).astype(str).to_numpy()
    xpos = np.arange(len(folds))
    ax2.plot(xpos, fold_metrics["CatBoost RMSE, м³"], marker="o", color=ORANGE,
             linewidth=1.7, label="CatBoost")
    ax2.plot(xpos, fold_metrics["База RMSE, м³"], marker="o", color=BLUE,
             linewidth=1.7, label="База 2022 = 2025")
    ax2.set_xticks(xpos, [f"Блок {f}" for f in folds])
    _style_axis(ax2, "RMSE по пяти последовательным блокам", "Тестовый блок")
    _style_legend(ax2, loc="upper right")
    return fig


def build_all_figures(result) -> dict[str, Figure]:
    """Все графики для интерфейса и выгрузки в PNG."""
    return {
        "00_historical_profile_2022_2025": historical_2022_2025_figure(result.history),
        "00_historical_totals_2022_2025": historical_totals_figure(result.history),
        "01_pipe_distribution": pipe_distribution_figure(result.forecast),
        "02_forecast_2028": forecast_2028_figure(result.forecast),
        "03_compare_2025_vs_2028": compare_2025_2028_figure(result.forecast),
        "04_model_accuracy": model_accuracy_figure(result.validation, result.metrics),
        "05_pred_vs_actual_readable": oof_readable_figure(result.validation),
        "06_pred_vs_actual_strips": oof_strips_figure(result.validation),
        "07_feature_importance": feature_importance_figure(result.feature_importance),
        "08_validation_metrics": validation_metrics_figure(result.metrics, result.fold_metrics),
    }
