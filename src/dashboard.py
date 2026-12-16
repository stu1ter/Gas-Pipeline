import pandas as pd
from PyQt6.QtCore import QEvent, Qt
from PyQt6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSplitter,
    QStackedWidget,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from analytics import AnalyticsEngine
from models.base import PredictionModel
from models.catboost import CatBoostCorrosionModel
from models.corrosion import CorrosionSpeedModel
from ui.charts import ChartRenderer
from ui.overlay import LoadingOverlay
from ui.table_manager import TableManager
from ui.theme import (
    APPLY_BUTTON_QSS,
    EXTRA_GROUP_QSS,
    FILTER_PANEL_QSS,
    SORT_BUTTON_QSS,
    TAB_WIDGET_QSS,
    Palette,
)
from ui.widgets import DetailCard, KpiCard, make_filter_field


class DashboardWindow(QMainWindow):
    def __init__(self, full_df: pd.DataFrame):
        super().__init__()
        self.setWindowTitle("Gas Pipeline")
        self.resize(1400, 900)

        self.full_df = full_df
        self.current_df = full_df.copy()
        self.engine = AnalyticsEngine(self.current_df)

        self.models: dict[str, PredictionModel] = {
            "victoria": CorrosionSpeedModel(),
            "catboost": CatBoostCorrosionModel(),
        }
        self.catboost_region = CatBoostCorrosionModel.REGION_NAME

        self._is_updating = False

        self._init_ui()
        self._load_initial_filters()

    def _init_ui(self):
        central = QWidget()
        central.setStyleSheet(f"background-color: {Palette.BG};")
        self.setCentralWidget(central)

        root = QVBoxLayout(central)
        root.setContentsMargins(12, 12, 12, 12)
        root.setSpacing(12)
        root.addWidget(self._build_filters())
        root.addLayout(self._build_kpi_row())
        root.addWidget(self._build_splitter(), stretch=1)

        self._overlay = LoadingOverlay(central, "Загрузка данных…")

    def _build_filters(self) -> QFrame:
        panel = QFrame()
        panel.setObjectName("FilterPanel")
        panel.setStyleSheet(FILTER_PANEL_QSS)

        outer = QVBoxLayout(panel)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(8)

        filters_row = QHBoxLayout()
        filters_row.setSpacing(16)

        main_group = QWidget()
        main_lay = QHBoxLayout(main_group)
        main_lay.setContentsMargins(0, 0, 0, 0)
        main_lay.setSpacing(12)

        self.combo_model, model_w = make_filter_field("Модель", 240)
        self.combo_model.addItem("Исторические данные", "history")
        self.combo_model.addItem(self.models["victoria"].name, "victoria")
        self.combo_model.addItem(self.models["catboost"].name, "catboost")
        self.combo_model.currentIndexChanged.connect(self._on_model_changed)
        main_lay.addWidget(model_w)

        self.combo_region, region_w = make_filter_field("Участок", 240)
        self.combo_region.currentIndexChanged.connect(self._on_region_changed)
        main_lay.addWidget(region_w)

        self.combo_year, year_w = make_filter_field("Год", 100)
        self.combo_year.setMaxVisibleItems(5)
        main_lay.addWidget(year_w)

        filters_row.addWidget(main_group)

        extra_group = QFrame()
        extra_group.setObjectName("ExtraGroup")
        extra_group.setStyleSheet(EXTRA_GROUP_QSS)
        extra_lay = QHBoxLayout(extra_group)
        extra_lay.setContentsMargins(12, 8, 12, 10)
        extra_lay.setSpacing(12)

        self.combo_loc, loc_w = make_filter_field("Расположение", 180)
        extra_lay.addWidget(loc_w)

        self.combo_haz, haz_w = make_filter_field("Опасность", 100)
        extra_lay.addWidget(haz_w)

        filters_row.addWidget(extra_group)
        filters_row.addStretch()

        outer.addLayout(filters_row)
        outer.addLayout(self._build_apply_button())

        return panel

    def _build_apply_button(self) -> QVBoxLayout:
        btn_box = QVBoxLayout()
        btn_box.setContentsMargins(0, 16, 0, 0)

        self.btn_apply = QPushButton("Применить фильтры")
        self.btn_apply.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_apply.setFixedHeight(34)
        self.btn_apply.setMaximumWidth(200)
        self.btn_apply.setStyleSheet(APPLY_BUTTON_QSS)
        self.btn_apply.clicked.connect(self.update_dashboard)

        btn_box.addWidget(self.btn_apply)
        btn_box.addStretch()

        return btn_box

    def _build_kpi_row(self) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setSpacing(12)
        self.kpi_total = KpiCard("Всего дефектов", Palette.KPI_BLUE)
        self.kpi_replacement = KpiCard("Требуют замены", Palette.KPI_ORANGE)
        self.kpi_max = KpiCard("Макс. глубина", Palette.KPI_RED)
        self.kpi_unique = KpiCard("Уникальных типов", Palette.KPI_PURPLE)
        for card in (self.kpi_total, self.kpi_replacement, self.kpi_max, self.kpi_unique):
            row.addWidget(card)
        return row

    def _build_splitter(self) -> QSplitter:
        splitter = QSplitter(Qt.Orientation.Vertical)
        splitter.setChildrenCollapsible(False)
        splitter.addWidget(self._build_charts())
        splitter.addWidget(self._build_table())
        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 2)
        splitter.setSizes([430, 340])
        self.dashboard_splitter = splitter
        return splitter

    def _build_charts(self) -> QWidget:
        self.chart_stack = QStackedWidget()
        self.chart_stack.setMinimumHeight(280)

        standard = QWidget()
        lay = QHBoxLayout(standard)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)

        self.chart_renderer = ChartRenderer(
            on_defect_clicked=self._on_chart_defect_clicked,
            on_class_clicked=self._on_chart_class_clicked,
            on_distance_clicked=self._on_chart_distance_clicked,
        )
        stretches = [10, 8, 11]
        for idx, canvas in enumerate(self.chart_renderer.get_canvases()):
            stretch = stretches[idx] if idx < len(stretches) else 10
            lay.addWidget(canvas, stretch=stretch)

        self.chart_stack.addWidget(standard)
        return self.chart_stack

    def _build_table(self) -> QWidget:
        w = QWidget()
        outer_lay = QHBoxLayout(w)
        outer_lay.setContentsMargins(0, 4, 0, 0)
        outer_lay.setSpacing(12)

        self.detail_card = DetailCard()
        outer_lay.addWidget(self.detail_card, stretch=1)

        self.table_tabs = QTabWidget()
        self.table_tabs.setStyleSheet(TAB_WIDGET_QSS)
        self.table_tabs.setTabsClosable(True)
        self.table_tabs.setMovable(False)

        self.table_manager = TableManager(self.table_tabs, self.detail_card)
        self.table_manager.setup_base_tabs()

        self.table_tabs.tabCloseRequested.connect(self.table_manager.close_tab)
        tab_bar = self.table_tabs.tabBar()
        if tab_bar is not None:
            tab_bar.installEventFilter(self)
        self.table_tabs.currentChanged.connect(self._on_tab_changed)

        self.btn_reset_sort = QPushButton("Сортировка по умолчанию")
        self.btn_reset_sort.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_reset_sort.setStyleSheet(SORT_BUTTON_QSS)
        self.btn_reset_sort.clicked.connect(
            lambda: self.table_manager.reset_sorting(self.table_tabs.currentIndex())
        )
        self.table_tabs.setCornerWidget(self.btn_reset_sort, Qt.Corner.TopRightCorner)

        outer_lay.insertWidget(0, self.table_tabs, stretch=4)
        return w

    def _load_initial_filters(self):
        self._update_region_list()
        self._on_region_changed()
        self.update_dashboard()

    def _update_region_list(self):
        model_key = self.combo_model.currentData()
        current_region = self.combo_region.currentText()

        if model_key == "catboost":
            regions = [self.catboost_region]
        elif model_key == "history":
            regions = sorted(self.full_df["Регион"].dropna().unique())
        else:
            years_count = self.full_df.groupby("Регион")["Год обследования"].nunique()
            valid_regions = years_count[years_count >= 2].index
            regions = sorted(valid_regions)

        self.combo_region.blockSignals(True)
        self.combo_region.clear()
        self.combo_region.addItems(regions)

        idx = self.combo_region.findText(current_region)
        if idx >= 0:
            self.combo_region.setCurrentIndex(idx)

        self.combo_region.blockSignals(False)
        self.combo_region.setEnabled(True)

    def _on_model_changed(self):
        self._update_region_list()
        self._on_region_changed()

    def _on_region_changed(self):
        region = self.combo_region.currentText()
        if not region:
            self.combo_year.clear()
            return

        model_key = self.combo_model.currentData()
        if model_key == "catboost":
            current_year = self.combo_year.currentText()
            years = [str(y) for y in CatBoostCorrosionModel.AVAILABLE_YEARS]
            self.combo_year.blockSignals(True)
            self.combo_year.clear()
            self.combo_year.addItems(years)
            idx = self.combo_year.findText(current_year)
            self.combo_year.setCurrentIndex(idx if idx >= 0 else len(years) - 1)
            self.combo_year.blockSignals(False)
            self.combo_year.setEnabled(True)

            for combo in (self.combo_loc, self.combo_haz):
                combo.blockSignals(True)
                combo.clear()
                combo.addItem("Все", "Все")
                combo.blockSignals(False)
                combo.setEnabled(True)
                combo.setToolTip("")
            return

        self.combo_year.setEnabled(True)
        for combo in (self.combo_loc, self.combo_haz):
            combo.setEnabled(True)
            combo.setToolTip("")

        df_region = self.full_df.loc[self.full_df["Регион"] == region]
        if model_key == "history":
            years = sorted(
                str(int(y)) for y in df_region["Год обследования"].dropna().unique()
            )
        else:
            hist_years = sorted(
                int(y) for y in df_region["Год обследования"].dropna().unique()
            )
            if hist_years:
                latest = max(hist_years)
                end_year = 2035
                years = [str(y) for y in range(latest + 1, end_year + 1)] if latest < end_year else []
            else:
                years = []

        self.combo_year.blockSignals(True)
        self.combo_year.clear()
        self.combo_year.addItems(years)
        self.combo_year.blockSignals(False)

        self._update_other_filters(df_region)

    def _update_other_filters(self, df: pd.DataFrame):
        self.combo_loc.blockSignals(True)
        self.combo_haz.blockSignals(True)

        self.combo_loc.clear()
        self.combo_loc.addItem("Все", "Все")
        if "Расположение" in df.columns:
            for loc in sorted(df["Расположение"].dropna().unique()):
                self.combo_loc.addItem(AnalyticsEngine.LOC_MAP.get(loc, loc), loc)

        self.combo_haz.clear()
        self.combo_haz.addItem("Все", "Все")
        if "Опасность" in df.columns:
            valid = [h for h in df["Опасность"].dropna().unique() if h in ["(a)", "(b)", "(c)"]]
            for haz in sorted(valid):
                self.combo_haz.addItem(haz, haz)

        self.combo_loc.blockSignals(False)
        self.combo_haz.blockSignals(False)

    def update_dashboard(self):
        if self._is_updating:
            return
        self._is_updating = True
        self.btn_apply.setEnabled(False)

        self._overlay.set_text("Загрузка данных…")
        central = self.centralWidget()
        if central:
            self._overlay.setGeometry(central.rect())
        self._overlay.raise_()
        self._overlay.show()

        QApplication.processEvents()

        try:
            self._perform_update()
        finally:
            self._overlay.hide()
            self.btn_apply.setEnabled(True)
            self._is_updating = False

    def _perform_update(self):
        region = self.combo_region.currentText()
        year_str = self.combo_year.currentText()
        if not region or not year_str:
            return

        year = int(year_str)
        model_key = self.combo_model.currentData()

        if "Расположение_аном" in self.full_df.columns and "Расположение" not in self.full_df.columns:
            self.full_df = self.full_df.rename(columns={"Расположение_аном": "Расположение"})

        filters = {
            "Расположение": self.combo_loc.currentData(),
            "Опасность": self.combo_haz.currentData(),
        }

        val_df = None
        val_metrics = None

        if model_key == "history":
            df_geo = self.full_df[
                (self.full_df["Регион"] == region) & (self.full_df["Год обследования"] == year)
            ]
            self.engine = AnalyticsEngine(df_geo)
            self.current_df = self.engine.filter_data(filters)
            self.engine.df = self.current_df
        else:
            model = self.models.get(model_key)
            if not model:
                return

            try:
                predicted_df = model.run(self.full_df, region, year)
            except Exception as e:
                QMessageBox.warning(self, "Ошибка модели", str(e))
                return

            if predicted_df.empty:
                QMessageBox.information(self, "Модель", "Недостаточно данных для прогноза.")
                return

            self.engine = AnalyticsEngine(predicted_df)
            self.current_df = self.engine.filter_data(filters)
            self.engine.df = self.current_df

            if hasattr(model, "validate"):
                val_df = model.validate(self.full_df, region)
                val_metrics = getattr(model, "last_validation_metrics", None)

        while self.table_tabs.count() > 2:
            self.table_tabs.removeTab(2)
        self.table_manager.custom_tables.clear()
        self.table_tabs.setCurrentIndex(0)

        if hasattr(self, "dashboard_splitter"):
            self.dashboard_splitter.setSizes([430, 340])
        self.chart_stack.setCurrentIndex(0)
        self._set_standard_kpi_titles()
        self._refresh_kpi()
        self.chart_renderer.redraw_all(
            self.engine,
            self.current_df,
            val_df=val_df,
            val_metrics=val_metrics,
        )
        self.table_manager.update_tables(self.engine)

    def _set_standard_kpi_titles(self):
        self.kpi_total.set_title("Всего дефектов")
        self.kpi_replacement.set_title("Требуют замены")
        self.kpi_max.set_title("Макс. глубина")
        self.kpi_unique.set_title("Уникальных типов")

    def _refresh_kpi(self):
        self._set_standard_kpi_titles()
        k = self.engine.get_kpis()
        self.kpi_total.set_value(k["total"])
        self.kpi_replacement.set_value(k["pipes_replacement"])
        self.kpi_max.set_value(f"{k['max_depth']} %")
        self.kpi_unique.set_value(k["unique_defects"])

    def resizeEvent(self, event):
        super().resizeEvent(event)
        central = self.centralWidget()
        if central and hasattr(self, "_overlay") and self._overlay:
            self._overlay.setGeometry(central.rect())
            self._overlay.raise_()

    def eventFilter(self, obj, event):
        tab_bar = self.table_tabs.tabBar()
        if (
            tab_bar is not None
            and obj == tab_bar
            and event.type() == QEvent.Type.MouseButtonPress
            and event.button() == Qt.MouseButton.MiddleButton
        ):
            index = tab_bar.tabAt(event.position().toPoint())
            if index >= 0:
                self.table_manager.close_tab(index)
                return True
        return super().eventFilter(obj, event)

    def _on_tab_changed(self, index):
        self.table_manager.refresh_detail_for_tab(index)

    def _on_chart_defect_clicked(self, label):
        if label == "Другие":
            return
        filtered_df = self.current_df[self.current_df["Характер особенности"] == label]
        self.table_manager.create_filtered_tab(label, filtered_df)

    def _on_chart_class_clicked(self, label):
        tab_name = f"Класс {label}"
        filtered_df = self.current_df[self.current_df["Опасность"] == label]
        self.table_manager.create_filtered_tab(tab_name, filtered_df)

    def _on_chart_distance_clicked(self, x_start: float, x_end: float):
        start_str = f"{int(x_start)}" if x_start.is_integer() else f"{x_start:.1f}"
        end_str = f"{int(x_end)}" if x_end.is_integer() else f"{x_end:.1f}"

        tab_name = f"Расстояние: {start_str} - {end_str} м"
        filtered_df = self.engine.get_data_by_distance_range(x_start, x_end)

        self.table_manager.create_filtered_tab(tab_name, filtered_df)
