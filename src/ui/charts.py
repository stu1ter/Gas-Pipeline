import pandas as pd
import matplotlib.ticker as ticker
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

        # Отключаем constrained_layout для пирога, чтобы работал tight_layout
        self.fig_pie = Figure(figsize=(6, 3), dpi=100, constrained_layout=False)
        self.canvas_pie = FigureCanvas(self.fig_pie)
        self.canvas_pie.mpl_connect('pick_event', self._on_pie_pick)

        self.fig_bar = Figure(figsize=(4, 3), dpi=100, constrained_layout=True)
        self.canvas_bar = FigureCanvas(self.fig_bar)
        self.canvas_bar.mpl_connect('pick_event', self._on_bar_pick)

        self.fig_top = Figure(figsize=(4, 3), dpi=100, constrained_layout=True)
        self.canvas_top = FigureCanvas(self.fig_top)
        self.canvas_top.mpl_connect('pick_event', self._on_hist_pick)

    def get_canvases(self) -> list[QWidget]:
        return [self.canvas_pie, self.canvas_bar, self.canvas_top]

    def _on_pie_pick(self, event):
        artist = event.artist
        if isinstance(artist, Wedge):
            label = getattr(artist, 'custom_label', None)
            if label and label != 'Другие' and self.on_defect_clicked:
                self.on_defect_clicked(label)

    def _on_bar_pick(self, event):
        artist = event.artist
        if isinstance(artist, Rectangle):
            label = getattr(artist, 'custom_label', None)
            if label and self.on_class_clicked:
                self.on_class_clicked(label)

    def _on_hist_pick(self, event):
        artist = event.artist
        if isinstance(artist, Rectangle):
            x_start = getattr(artist, 'custom_x_start', None)
            x_end = getattr(artist, 'custom_x_end', None)
            if x_start is not None and x_end is not None and self.on_distance_clicked:
                self.on_distance_clicked(x_start, x_end)

    def redraw_all(self, engine, current_df: pd.DataFrame):
        self._draw_defect_types(engine)
        self._draw_danger_classes(engine)
        self._draw_distance_concentration(engine)

        # Просто перерисовываем холсты, tight_layout уже применен внутри методов
        self.canvas_pie.draw_idle()
        self.canvas_bar.draw_idle()
        self.canvas_top.draw_idle()

    def _theme(self, ax, title):
        ax.set_facecolor(self.DARK_BG)
        ax.figure.patch.set_facecolor(self.DARK_BG)
        ax.set_title(title, fontsize=10, fontweight="bold", color=Palette.TEXT)
        ax.tick_params(colors=Palette.TEXT_DIM, labelsize=8)
        ax.xaxis.label.set_color(Palette.TEXT_DIM)
        ax.yaxis.label.set_color(Palette.TEXT_DIM)
        for s in ax.spines.values():
            s.set_color(self.SPINE)

    def _draw_defect_types(self, engine):
        fig = self.fig_pie
        fig.clear()

        # ВАЖНО: возвращаем ручную настройку холста, чтобы убрать отступ слева
        fig.set_size_inches(6, 3)
        ax = fig.add_subplot(111)

        data = engine.get_defect_types_chart_data()
        if not data.empty:
            if len(data) > 5:
                head = data.head(5)
                others = pd.Series([data.iloc[5:].sum()], index=["Другие"])
                plot_data = pd.concat([head, others])
            else:
                plot_data = data

            # Возвращаем стандартный радиус (1.0), чтобы круг был крупным
            wedges, _, autotexts = ax.pie(
                plot_data, labels=None, autopct="%1.0f%%",
                startangle=140, radius=1.0,
                textprops={"fontsize": 8, "color": Palette.TEXT},
                wedgeprops={"edgecolor": Palette.BG, "linewidth": 1},
            )

            for autotext in autotexts:
                autotext.set_color(Palette.TEXT)

            for i, wedge in enumerate(wedges):
                wedge.set_picker(True)
                wedge.custom_label = str(plot_data.index[i])

            # Прижимаем легенду вплотную
            ax.legend(
                wedges,
                [str(x) for x in plot_data.index],
                loc="center left",
                bbox_to_anchor=(0.95, 0.5),
                fontsize=8,
                frameon=False,
                labelcolor=Palette.TEXT
            )

            # ВРУЧНУЮ убираем отступ слева (left=0.0) и сверху/снизу
            # right=0.75 оставляет место для легенды
            fig.subplots_adjust(left=0.0, right=0.75, top=0.9, bottom=0.05)

        else:
            ax.text(0.5, 0.5, "Нет данных", ha="center", va="center",
                    color=Palette.TEXT_DIM)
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
                ax.text(w + max(values)*0.02, bar.get_y() + bar.get_height() / 2,
                        f"{int(w)}", va="center", ha="left", fontsize=9,
                        color=Palette.TEXT, fontweight="bold")

            ax.set_xlim(0, max(values) * 1.15)
            ax.set_xlabel("Кол-во дефектов", fontsize=8)
            ax.spines['top'].set_visible(False)
            ax.spines['right'].set_visible(False)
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
                    return f"{int(x/1000)}k"
                return f"{int(x)}"

            ax.xaxis.set_major_formatter(ticker.FuncFormatter(format_distance))

            for i, patch in enumerate(patches):
                patch.set_picker(True)
                patch.custom_x_start = bins[i]
                patch.custom_x_end = bins[i+1]
        else:
            ax.text(0.5, 0.5, "Нет данных", ha="center", va="center",
                    color=Palette.TEXT_DIM)

        self._theme(ax, "Концентрация по расстоянию")
