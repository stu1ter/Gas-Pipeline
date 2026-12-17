import numpy as np
import pandas as pd
from matplotlib import ticker
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.figure import Figure
from matplotlib.patches import Rectangle, Wedge
from PyQt6.QtWidgets import QWidget

from .theme import Palette


class ChartRenderer:
    DARK_BG = Palette.PANEL
    SPINE = Palette.BORDER

    def __init__(self, on_defect_clicked=None, on_class_clicked=None, on_distance_clicked=None):
        self.on_defect_clicked = on_defect_clicked
        self.on_class_clicked = on_class_clicked
        self.on_distance_clicked = on_distance_clicked

        # Отключаем constrained_layout для левого холста, чтобы корректно работал subplots_adjust
        self.fig_pie = Figure(figsize=(6, 3), dpi=100, constrained_layout=False)
        self.canvas_pie = FigureCanvas(self.fig_pie)
        self.canvas_pie.mpl_connect("pick_event", self._on_pie_pick)

        self._profile_df = pd.DataFrame()
        self._ax_profile = None
        self._annot = None
        self._hover_point = None
        self._hover_line = None
        self._bg_cache = None
        self._last_hover_idx = None

        self.canvas_pie.mpl_connect("motion_notify_event", self._on_profile_hover)
        self.canvas_pie.mpl_connect("button_press_event", self._on_profile_click)
        self.canvas_pie.mpl_connect("resize_event", lambda _e: setattr(self, "_bg_cache", None))

        self.fig_bar = Figure(figsize=(4, 3), dpi=100, constrained_layout=True)
        self.canvas_bar = FigureCanvas(self.fig_bar)
        self.canvas_bar.mpl_connect("pick_event", self._on_bar_pick)

        self.fig_top = Figure(figsize=(4, 3), dpi=100, constrained_layout=True)
        self.canvas_top = FigureCanvas(self.fig_top)
        self.canvas_top.mpl_connect("pick_event", self._on_hist_pick)

    def get_canvases(self) -> list[QWidget]:
        return [self.canvas_pie, self.canvas_bar, self.canvas_top]

    def _on_pie_pick(self, event):
        artist = event.artist
        if isinstance(artist, Wedge):
            label = getattr(artist, "custom_label", None)
            if label and label != "Другие" and self.on_defect_clicked:
                self.on_defect_clicked(label)

    def _on_bar_pick(self, event):
        artist = event.artist
        if isinstance(artist, Rectangle):
            label = getattr(artist, "custom_label", None)
            if label and self.on_class_clicked:
                self.on_class_clicked(label)

    def _on_hist_pick(self, event):
        artist = event.artist
        if isinstance(artist, Rectangle):
            x_start = getattr(artist, "custom_x_start", None)
            x_end = getattr(artist, "custom_x_end", None)
            if x_start is not None and x_end is not None and self.on_distance_clicked:
                self.on_distance_clicked(x_start, x_end)

    def _hide_hover_elements(self):
        if self._last_hover_idx is None:
            return
        self._last_hover_idx = None
        if self._annot:
            self._annot.set_visible(False)
        if self._hover_point:
            self._hover_point.set_visible(False)
        if self._hover_line:
            self._hover_line.set_visible(False)

        if self._bg_cache is not None:
            self.canvas_pie.restore_region(self._bg_cache)
            self.canvas_pie.blit(self.fig_pie.bbox)
        else:
            self.canvas_pie.draw_idle()

    def _on_profile_hover(self, event):
        if (
            self._profile_df.empty
            or self._annot is None
            or self._ax_profile is None
            or event.inaxes != self._ax_profile
            or event.xdata is None
        ):
            self._hide_hover_elements()
            return

        x_vals = self._profile_df["dist_mid_km"].to_numpy()
        idx = int(np.argmin(np.abs(x_vals - event.xdata)))
        row = self._profile_df.iloc[idx]

        x_span = max(float(x_vals.max() - x_vals.min()), 1.0)
        if abs(event.xdata - row["dist_mid_km"]) > x_span * 0.05:
            self._hide_hover_elements()
            return

        if idx == self._last_hover_idx:
            return
        self._last_hover_idx = idx

        if self._bg_cache is None:
            self.canvas_pie.draw()
            self._bg_cache = self.canvas_pie.copy_from_bbox(self.fig_pie.bbox)

        diff = row["pred_max"] - row["hist_max"]
        sign = "+" if diff >= 0 else ""
        text = (
            f"Участок: {row['dist_start_km']}–{row['dist_end_km']} км\n"
            f"История: {row['hist_max']:.1f}%\n"
            f"Прогноз: {row['pred_max']:.1f}% ({sign}{diff:.1f}%)"
        )

        self._annot.xy = (row["dist_mid_km"], row["pred_max"])
        self._annot.set_text(text)
        self._annot.set_visible(True)

        x_offset = -125 if row["dist_mid_km"] > x_vals.min() + x_span * 0.65 else 10
        y_offset = -45 if row["pred_max"] > 75.0 else 10
        self._annot.set_position((x_offset, y_offset))

        if self._hover_line:
            self._hover_line.set_xdata([row["dist_mid_km"], row["dist_mid_km"]])
            self._hover_line.set_visible(True)

        if self._hover_point:
            offsets = np.asarray(
                [
                    [row["dist_mid_km"], row["pred_max"]],
                    [row["dist_mid_km"], row["hist_max"]],
                ],
                dtype=float,
            )
            self._hover_point.set_offsets(offsets)
            self._hover_point.set_visible(True)

        self.canvas_pie.restore_region(self._bg_cache)
        if self._hover_line:
            self._ax_profile.draw_artist(self._hover_line)
        if self._hover_point:
            self._ax_profile.draw_artist(self._hover_point)
        self._ax_profile.draw_artist(self._annot)
        self.canvas_pie.blit(self.fig_pie.bbox)

    def _on_profile_click(self, event):
        if (
            self._profile_df.empty
            or self._ax_profile is None
            or event.inaxes != self._ax_profile
            or event.xdata is None
            or event.button != 1
            or not self.on_distance_clicked
        ):
            return

        x_vals = self._profile_df["dist_mid_km"].to_numpy()
        idx = int(np.argmin(np.abs(x_vals - event.xdata)))
        row = self._profile_df.iloc[idx]

        x_span = max(float(x_vals.max() - x_vals.min()), 1.0)
        if abs(event.xdata - row["dist_mid_km"]) <= x_span * 0.05:
            self.on_distance_clicked(float(row["x_start"]), float(row["x_end"]))

    def _draw_depth_profile(self, engine, current_df: pd.DataFrame):
        fig = self.fig_pie
        fig.clear()
        ax = fig.add_subplot(111)
        self._ax_profile = ax

        profile_df = engine.get_depth_profile_data(bins=30)
        self._profile_df = profile_df

        if not profile_df.empty:
            x = profile_df["dist_mid_km"].to_numpy(dtype=float)
            y_hist = profile_df["hist_max"].to_numpy(dtype=float)
            y_pred = profile_df["pred_max"].to_numpy(dtype=float)

            target_year = None
            if "Год обследования" in current_df.columns:
                years = pd.Series(pd.to_numeric(current_df["Год обследования"], errors="coerce")).dropna()
                if not years.empty:
                    target_year = int(float(years.max()))

            pred_label = f"Прогноз ({target_year})" if target_year else "Прогноз"

            hist_cols = [str(c) for c in current_df.columns if str(c).startswith("Глубина (ист.")]
            hist_label = "История"
            if hist_cols:
                digits = "".join(ch for ch in hist_cols[0] if ch.isdigit())
                if digits:
                    hist_label = f"История ({digits})"

            ax.plot(
                x, y_pred, color="#FF7043", linewidth=1.8, marker="o", markersize=3.5, label=pred_label
            )
            ax.fill_between(x, y_hist, y_pred, color="#FF7043", alpha=0.18)

            ax.plot(
                x, y_hist, color=Palette.ACCENT, linewidth=1.8, marker="o", markersize=3.5, label=hist_label
            )
            ax.fill_between(x, 0, y_hist, color=Palette.ACCENT, alpha=0.12)
            ax.set_xlabel("Расстояние вдоль трубы, км", fontsize=8)
            ax.set_ylabel("Макс. глубина, %", fontsize=8)
            ax.spines["top"].set_visible(False)
            ax.spines["right"].set_visible(False)
            ax.grid(True, linestyle="--", alpha=0.15, color=Palette.TEXT)
            ax.set_axisbelow(True)

            finite_pred = y_pred[np.isfinite(y_pred)]
            y_max = max(float(np.max(finite_pred)), 10.0) if len(finite_pred) else 10.0
            ax.set_ylim(0, min(105.0, y_max * 1.15))
            ax.margins(x=0.02)

            leg = ax.legend(
                loc="upper right",
                bbox_to_anchor=(0.94, 0.98),
                frameon=True,
                facecolor=Palette.PANEL_ALT,
                edgecolor=Palette.BORDER,
                fontsize=8,
            )
            for text in leg.get_texts():
                text.set_color(Palette.TEXT)

            self._hover_line = ax.axvline(
                x[0], color="#FFFFFF", linestyle="--", linewidth=0.8, alpha=0.4, zorder=4, visible=False, animated=True
            )
            self._hover_point = ax.scatter(
                [], [], color="#FFFFFF", s=35, zorder=5, visible=False, animated=True
            )
            self._annot = ax.annotate(
                "",
                xy=(0, 0),
                xytext=(10, 10),
                textcoords="offset points",
                bbox={"boxstyle": "round,pad=0.4", "fc": Palette.PANEL_ALT, "ec": Palette.ACCENT, "lw": 1},
                color=Palette.TEXT,
                fontsize=8,
                zorder=6,
                animated=True,
            )
            self._annot.set_visible(False)
            self._bg_cache = None
            self._last_hover_idx = None

            fig.subplots_adjust(left=0.11, right=0.97, top=0.88, bottom=0.17)
        else:
            ax.text(0.5, 0.5, "Нет данных для сравнения", ha="center", va="center", color=Palette.TEXT_DIM)
            fig.subplots_adjust(left=0.05, right=0.95, top=0.9, bottom=0.1)

        self._theme(ax, "Максимальная глубина коррозии по длине трубы")

    def redraw_all(
        self,
        engine,
        current_df: pd.DataFrame,
        val_df: pd.DataFrame | None = None,
        val_metrics: dict | None = None,
    ):
        self._bg_cache = None
        self._last_hover_idx = None

        hist_cols = [c for c in current_df.columns if str(c).startswith("Глубина (ист.")]
        is_prediction = len(hist_cols) > 0

        if is_prediction:
            self._draw_depth_profile(engine, current_df)
        else:
            self._profile_df = pd.DataFrame()
            self._ax_profile = None
            self._annot = None
            self._hover_point = None
            self._hover_line = None
            self._draw_defect_types(engine)

        self._draw_danger_classes(engine)

        if is_prediction and val_df is not None:
            self._draw_model_accuracy(val_df, val_metrics=val_metrics)
        else:
            self._draw_distance_concentration(engine)

        self.canvas_pie.draw_idle()
        self.canvas_bar.draw_idle()
        self.canvas_top.draw_idle()

    def _theme(self, ax, title):
        ax.set_facecolor(self.DARK_BG)
        ax.figure.patch.set_facecolor(self.DARK_BG)
        ax.set_title(title, fontsize=10, fontweight="bold", fontfamily="Segoe UI", color=Palette.TEXT, pad=8)
        ax.tick_params(colors=Palette.TEXT_DIM, labelsize=8)
        ax.xaxis.label.set_color(Palette.TEXT_DIM)
        ax.yaxis.label.set_color(Palette.TEXT_DIM)
        for s in ax.spines.values():
            s.set_color(self.SPINE)

    def _draw_defect_types(self, engine):
        fig = self.fig_pie
        fig.clear()
        ax = fig.add_subplot(111)

        data = engine.get_defect_types_chart_data()
        if not data.empty:
            if len(data) > 5:
                head = data.head(5)
                others = pd.Series([data.iloc[5:].sum()], index=["Другие"])
                plot_data = pd.concat([head, others])
            else:
                plot_data = data

            wedges, _, autotexts = ax.pie(
                plot_data,
                labels=None,
                autopct="%1.0f%%",
                startangle=140,
                radius=1.0,
                textprops={"fontsize": 8, "color": Palette.TEXT},
                wedgeprops={"edgecolor": Palette.BG, "linewidth": 1},
            )

            for autotext in autotexts:
                autotext.set_color(Palette.TEXT)

            for i, wedge in enumerate(wedges):
                wedge.set_picker(True)
                wedge.custom_label = str(plot_data.index[i])

            ax.legend(
                wedges,
                [str(x) for x in plot_data.index],
                loc="center left",
                bbox_to_anchor=(0.95, 0.5),
                fontsize=8,
                frameon=False,
                labelcolor=Palette.TEXT,
            )

            fig.subplots_adjust(left=0.0, right=0.75, top=0.9, bottom=0.05)
        else:
            ax.text(0.5, 0.5, "Нет данных", ha="center", va="center", color=Palette.TEXT_DIM)
            fig.subplots_adjust(left=0.0, right=1.0, top=0.9, bottom=0.1)

        self._theme(ax, "Типы дефектов")

    def _draw_danger_classes(self, engine):
        fig = self.fig_bar
        fig.clear()
        ax = fig.add_subplot(111)

        data = engine.get_danger_classes_data()

        labels = []
        values = []
        colors = []

        class_info = [
            ("(a)", data["(a)"], "#FF5252"),
            ("(b)", data["(b)"], "#FFA726"),
            ("(c)", data["(c)"], "#FFEB3B"),
        ]

        for label, val, color in class_info:
            if val > 0:
                labels.append(label)
                values.append(val)
                colors.append(color)

        if values:
            bars = ax.barh(labels, values, color=colors, edgecolor=Palette.BG, height=0.6)
            ax.invert_yaxis()

            for bar, label in zip(bars, labels):
                bar.set_picker(True)
                bar.custom_label = label

                w = bar.get_width()
                ax.text(
                    w + max(values) * 0.02,
                    bar.get_y() + bar.get_height() / 2,
                    f"{int(w)}",
                    va="center",
                    ha="left",
                    fontsize=9,
                    color=Palette.TEXT,
                    fontweight="bold",
                )

            ax.set_xlim(0, max(values) * 1.15)
            ax.set_xlabel("Кол-во дефектов", fontsize=8)
            ax.spines["top"].set_visible(False)
            ax.spines["right"].set_visible(False)
            ax.grid(axis="x", alpha=0.15, color=Palette.TEXT)
            ax.set_axisbelow(True)
        else:
            ax.text(0.5, 0.5, "Нет данных", ha="center", va="center", color=Palette.TEXT_DIM)
            ax.set_yticks([])

        self._theme(ax, "Распределение по классам")

    def _draw_distance_concentration(self, engine):
        fig = self.fig_top
        fig.clear()
        ax = fig.add_subplot(111)

        distances = engine.get_distance_chart_data()

        if distances:
            _, bins, patches = ax.hist(
                distances, bins=30, color=Palette.KPI_PURPLE, edgecolor=Palette.BG
            )
            ax.set_xlabel("Расстояние, м", fontsize=8)
            ax.set_ylabel("Кол-во дефектов", fontsize=8)
            ax.grid(axis="y", alpha=0.15, color=Palette.TEXT)

            def format_distance(x, pos):
                if x >= 1000:
                    return f"{int(x / 1000)}k"
                return f"{int(x)}"

            ax.xaxis.set_major_formatter(ticker.FuncFormatter(format_distance))

            for i, patch in enumerate(patches):
                patch.set_picker(True)
                patch.custom_x_start = bins[i]
                patch.custom_x_end = bins[i + 1]
        else:
            ax.text(0.5, 0.5, "Нет данных", ha="center", va="center", color=Palette.TEXT_DIM)

        self._theme(ax, "Концентрация по расстоянию")

    @staticmethod
    def _oof_metrics_fallback(actual_m3: np.ndarray, pred_m3: np.ndarray) -> dict:
        mae = float(np.mean(np.abs(actual_m3 - pred_m3)))
        rmse = float(np.sqrt(np.mean((actual_m3 - pred_m3) ** 2)))
        denom = float(np.sum((actual_m3 - actual_m3.mean()) ** 2))
        r2 = float(1 - np.sum((actual_m3 - pred_m3) ** 2) / denom) if denom > 0 else np.nan
        return {"n": int(len(actual_m3)), "mae": mae, "rmse": rmse, "r2": r2}

    def _draw_model_accuracy(self, val_df: pd.DataFrame, val_metrics: dict | None = None):
        _ = val_metrics
        fig = self.fig_top
        fig.clear()
        ax = fig.add_subplot(111)

        if val_df is not None and not val_df.empty:
            oof_cols = {"distance_m", "volume_2025", "volume_2025_pred"}
            if oof_cols.issubset(val_df.columns):
                ordered = val_df.sort_values("distance_m").reset_index(drop=True).copy()
                x = pd.to_numeric(ordered["distance_m"], errors="coerce").to_numpy(dtype=float)
                actual = pd.to_numeric(ordered["volume_2025"], errors="coerce")
                predicted = pd.to_numeric(ordered["volume_2025_pred"], errors="coerce")

                valid = (
                    np.isfinite(x)
                    & np.isfinite(actual.to_numpy(dtype=float))
                    & np.isfinite(predicted.to_numpy(dtype=float))
                )
                x = x[valid]
                actual_smooth = (
                    actual[valid].rolling(20, center=True, min_periods=1).mean().to_numpy(dtype=float)
                )
                pred_smooth = (
                    predicted[valid].rolling(20, center=True, min_periods=1).mean().to_numpy(dtype=float)
                )

                if len(x) > 0:
                    ax.plot(x, actual_smooth, color=Palette.ACCENT, linewidth=1.6, label="Факт, окно 20 труб")
                    ax.plot(x, pred_smooth, color="#FF7043", linewidth=1.6, label="Прогноз, окно 20 труб")
                    ax.set_xlabel("Расстояние вдоль трассы, м", fontsize=8)
                    ax.set_ylabel("Объём, м³", fontsize=8)
                    ax.spines["top"].set_visible(False)
                    ax.spines["right"].set_visible(False)
                    ax.grid(True, linestyle="--", alpha=0.15, color=Palette.TEXT)
                    ax.set_axisbelow(True)

                    leg = ax.legend(
                        loc="upper right",
                        frameon=True,
                        facecolor=Palette.PANEL_ALT,
                        edgecolor=Palette.BORDER,
                        fontsize=7.5,
                    )
                    for text in leg.get_texts():
                        text.set_color(Palette.TEXT)

                    self._theme(ax, "Точность модели")
                    return

            if {"fact_pct", "pred_pct"}.issubset(val_df.columns):
                x = np.arange(1, len(val_df) + 1)
                y_fact = pd.to_numeric(val_df["fact_pct"], errors="coerce").to_numpy(dtype=float)
                y_pred = pd.to_numeric(val_df["pred_pct"], errors="coerce").to_numpy(dtype=float)
                latest_year = int(val_df["latest_year"].iloc[0]) if "latest_year" in val_df.columns else ""
                fact_label = f"Факт ({latest_year})" if latest_year else "Факт"

                ax.plot(x, y_fact, color=Palette.ACCENT, linewidth=1.6, marker="o", markersize=3, label=fact_label)
                ax.plot(
                    x,
                    y_pred,
                    color="#FF7043",
                    linewidth=1.6,
                    linestyle="--",
                    marker="s",
                    markersize=3,
                    label="Прогноз",
                )
                ax.set_xlabel("Тестовые трубы (каждая 5-я)", fontsize=8)
                ax.set_ylabel("Макс. глубина, %", fontsize=8)
                ax.spines["top"].set_visible(False)
                ax.spines["right"].set_visible(False)
                ax.grid(True, linestyle="--", alpha=0.15, color=Palette.TEXT)
                ax.set_axisbelow(True)

                leg = ax.legend(
                    loc="upper right",
                    frameon=True,
                    facecolor=Palette.PANEL_ALT,
                    edgecolor=Palette.BORDER,
                    fontsize=7.5,
                )
                for text in leg.get_texts():
                    text.set_color(Palette.TEXT)

                self._theme(ax, "Точность модели")
                return

        ax.text(0.5, 0.5, "Недостаточно данных для теста", ha="center", va="center", color=Palette.TEXT_DIM)
        self._theme(ax, "Точность модели")
