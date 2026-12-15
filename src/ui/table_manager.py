import pandas as pd
from PyQt6.QtCore import QObject, QSortFilterProxyModel, Qt
from PyQt6.QtWidgets import QTabBar, QTabWidget, QVBoxLayout, QWidget

from analytics import AnalyticsEngine
from data import PandasModel
from ui.widgets import DataTable, TabCloseButton


# Управляет вкладками, таблицами и их моделями данных
class TableManager(QObject):
    def __init__(self, tab_widget: QTabWidget, detail_card):
        super().__init__(tab_widget)

        self.tabs = tab_widget
        self.detail_card = detail_card
        self.engine = None

        self.table_all = DataTable()
        self.table_summary = DataTable()

        self.proxy_all = None
        self.proxy_summary = None

        self.custom_tables = []

    # Создает базовые вкладки и скрывает у них крестики
    def setup_base_tabs(self):
        tab_all_widget, self.table_all = self._create_table_widget()
        self.tabs.addTab(tab_all_widget, "Все аномалии")

        tab_summary_widget, self.table_summary = self._create_table_widget()
        self.tabs.addTab(tab_summary_widget, "Сводка по трубам")

        tab_bar = self.tabs.tabBar()
        if tab_bar is not None:
            for i in range(2):
                spacer = QWidget()
                spacer.setFixedSize(18, 18)
                spacer.setStyleSheet("background: transparent;")
                spacer.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
                tab_bar.setTabButton(i, QTabBar.ButtonPosition.RightSide, spacer)

    # Создает контейнер с таблицей
    def _create_table_widget(self) -> tuple[QWidget, DataTable]:
        container = QWidget()
        lay = QVBoxLayout(container)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)
        table = DataTable()
        lay.addWidget(table)
        return container, table

    # Обновляет данные во всех базовых таблицах
    def update_tables(self, engine: AnalyticsEngine):
        self.engine = engine
        self.tabs.setTabText(0, "Все аномалии")
        self.tabs.setTabText(1, "Сводка по трубам")
        self._setup_base_table(0, self.table_all, 'proxy_all', 'source_all')
        self._setup_base_table(1, self.table_summary, 'proxy_summary', 'source_summary')

    def update_forecast_tables(
        self, forecast: pd.DataFrame, feature_importance: pd.DataFrame,
        first_title: str = "Прогноз по трубам",
        second_title: str = "Важность признаков",
    ):
        """Use the dashboard's existing table tabs for CatBoost results."""
        self.engine = None
        self.tabs.setTabText(0, first_title)
        self.tabs.setTabText(1, second_title)
        self._set_direct_table(
            self.table_all, forecast, 'proxy_all', 'source_all', mode=0
        )
        self._set_direct_table(
            self.table_summary, feature_importance, 'proxy_summary', 'source_summary', mode=1
        )
        self.detail_card.clear()

    def _set_direct_table(self, table, display: pd.DataFrame, proxy_attr: str,
                          source_attr: str, mode: int):
        display = display.reset_index(drop=True).copy()
        source_model = PandasModel(display)
        proxy_model = QSortFilterProxyModel(self.tabs)
        proxy_model.setSourceModel(source_model)
        proxy_model.setSortRole(Qt.ItemDataRole.UserRole)
        table.setModel(proxy_model)
        setattr(self, proxy_attr, proxy_model)
        setattr(self, source_attr, source_model)

        for column in range(len(display.columns)):
            table.setColumnHidden(column, False)
        table.resizeColumnsToContents()
        header = table.horizontalHeader()
        if header:
            header.setStretchLastSection(True)
            header.setSectionResizeMode(header.ResizeMode.Interactive)

        selection = table.selectionModel()
        if selection is not None:
            try:
                selection.selectionChanged.disconnect()
            except TypeError:
                pass
            selection.selectionChanged.connect(
                lambda selected, deselected, p=proxy_model, m=mode:
                    self._on_row_selected(selected, p, m)
            )

        if proxy_model.rowCount() > 0:
            table.selectRow(0)
        else:
            self.detail_card.clear()

    # Настраивает конкретную базовую таблицу
    def _setup_base_table(self, mode: int, table: DataTable, proxy_attr: str, source_attr: str):
        if self.engine is None:
            return

        display = self.engine.get_table_data(mode=mode)

        if mode == 0:
            hist_cols = [c for c in display.columns if str(c).startswith("Глубина (ист.")]
            expected_cols = [
                "Номер трубы", "Расстояние, м", "Глубина, %",
                *hist_cols,
                "Характер особенности", "Расположение", "Опасность",
            ]
            visible_cols_count = sum(1 for c in expected_cols if c in display.columns)
        else:
            visible_cols_count = 5

        if display.empty:
            table.setModel(PandasModel(display))
            setattr(self, proxy_attr, None)
            return

        source_model = PandasModel(display)
        proxy_model = QSortFilterProxyModel(self.tabs)
        proxy_model.setSourceModel(source_model)
        proxy_model.setSortRole(Qt.ItemDataRole.UserRole)

        table.setModel(proxy_model)
        setattr(self, proxy_attr, proxy_model)
        setattr(self, source_attr, source_model)

        for i in range(len(display.columns)):
            table.setColumnHidden(i, i >= visible_cols_count)

        table.resizeColumnsToContents()

        header = table.horizontalHeader()
        if header:
            header.setStretchLastSection(False)
            header.setSectionResizeMode(header.ResizeMode.Stretch)

        sel_model = table.selectionModel()
        if sel_model is not None:
            try:
                sel_model.selectionChanged.disconnect()
            except TypeError:
                pass

            sel_model.selectionChanged.connect(
                lambda sel, des, p=proxy_model, m=mode: self._on_row_selected(sel, p, m)
            )

        if proxy_model.rowCount() > 0:
            table.selectRow(0)
        else:
            self.detail_card.clear()

    # Обработчик выбора строки в базовой таблице
    def _on_row_selected(self, selected, proxy_model, mode: int):
        indexes = selected.indexes()
        if not indexes:
            self.detail_card.clear()
            return

        source_index = proxy_model.mapToSource(indexes[0])
        row = source_index.row()
        model = proxy_model.sourceModel()

        if isinstance(model, PandasModel):
            data = model.get_row_dict(row)
            if self.engine is not None:
                pipe_num = data.get("Номер трубы")
                if pipe_num and pipe_num != "Нет данных":
                    pipe_data = self.engine.get_pipe_details(str(pipe_num))
                    if pipe_data:
                        self.detail_card.set_data(pipe_data)
                        return
            self.detail_card.set_data(data)

    # Создает новую вкладку с отфильтрованными данными
    def create_filtered_tab(self, tab_name: str, filtered_df, engine: AnalyticsEngine = None):
        for i in range(self.tabs.count()):
            if self.tabs.tabText(i) == tab_name:
                self.tabs.setCurrentIndex(i)
                return

        if filtered_df.empty:
            return

        temp_engine = AnalyticsEngine(filtered_df)
        display = temp_engine.get_table_data(mode=0)

        if display.empty:
            return

        tab_widget, empty_table = self._create_table_widget()

        source_model = PandasModel(display)
        proxy_model = QSortFilterProxyModel(self.tabs)
        proxy_model.setSourceModel(source_model)
        proxy_model.setSortRole(Qt.ItemDataRole.UserRole)

        empty_table.setModel(proxy_model)

        hist_cols = [c for c in display.columns if str(c).startswith("Глубина (ист.")]
        expected_cols = [
            "Номер трубы", "Расстояние, м", "Глубина, %",
            *hist_cols,
            "Характер особенности", "Расположение", "Опасность",
        ]
        visible_cols_count = sum(1 for c in expected_cols if c in display.columns)

        for i in range(len(display.columns)):
            empty_table.setColumnHidden(i, i >= visible_cols_count)

        empty_table.resizeColumnsToContents()
        header = empty_table.horizontalHeader()
        if header:
            header.setStretchLastSection(False)
            header.setSectionResizeMode(header.ResizeMode.Stretch)

        sel_model = empty_table.selectionModel()
        if sel_model is not None:
            sel_model.selectionChanged.connect(
                lambda sel, des, p=proxy_model: self._on_custom_row_selected(sel, p)
            )

        if proxy_model.rowCount() > 0:
            empty_table.selectRow(0)

        self.custom_tables.append({
            'table': empty_table,
            'proxy': proxy_model,
            'source': source_model
        })

        self.tabs.addTab(tab_widget, tab_name)

        new_index = self.tabs.count() - 1
        close_btn = TabCloseButton()
        close_btn.clicked.connect(self._on_close_tab_clicked)

        tab_bar = self.tabs.tabBar()
        if tab_bar is not None:
            tab_bar.setTabButton(
                new_index, QTabBar.ButtonPosition.RightSide, close_btn
            )

        self.tabs.setCurrentIndex(new_index)

    # Определяет вкладку по нажатой кнопке и закрывает её
    def _on_close_tab_clicked(self):
        btn = self.sender()
        tab_bar = self.tabs.tabBar()
        if btn and tab_bar:
            for i in range(self.tabs.count()):
                if tab_bar.tabButton(i, QTabBar.ButtonPosition.RightSide) == btn:
                    self.close_tab(i)
                    break

    # Обработчик выбора строки в кастомной таблице
    def _on_custom_row_selected(self, selected, proxy_model):
        indexes = selected.indexes()
        if not indexes:
            self.detail_card.clear()
            return

        source_index = proxy_model.mapToSource(indexes[0])
        row = source_index.row()
        model = proxy_model.sourceModel()

        if isinstance(model, PandasModel):
            self.detail_card.set_data(model.get_row_dict(row))

    # Закрывает вкладку и удаляет её из списка
    def close_tab(self, index: int):
        if index <= 1:
            return

        self.tabs.removeTab(index)
        custom_index = index - 2
        if 0 <= custom_index < len(self.custom_tables):
            self.custom_tables.pop(custom_index)

    # Сбрасывает сортировку для активной вкладки
    def reset_sorting(self, current_index: int):
        if current_index == 0:
            table, proxy = self.table_all, self.proxy_all
        elif current_index == 1:
            table, proxy = self.table_summary, self.proxy_summary
        else:
            custom_idx = current_index - 2
            if custom_idx < len(self.custom_tables):
                tab_data = self.custom_tables[custom_idx]
                table, proxy = tab_data['table'], tab_data['proxy']
            else:
                return

        if proxy is not None:
            proxy.sort(-1)
            if proxy.rowCount() > 0:
                table.selectRow(0)

    # Публичный метод для обновления карточки деталей при смене вкладки
    def refresh_detail_for_tab(self, index: int):
        if index == 0:
            table, proxy, mode = self.table_all, self.proxy_all, 0
        elif index == 1:
            table, proxy, mode = self.table_summary, self.proxy_summary, 1
        else:
            custom_idx = index - 2
            if custom_idx < len(self.custom_tables):
                tab_data = self.custom_tables[custom_idx]
                table, proxy = tab_data['table'], tab_data['proxy']
                mode = -1  # Специальный маркер для кастомных вкладок
            else:
                return

        if proxy is None:
            self.detail_card.clear()
            return

        sel_model = table.selectionModel()
        if sel_model is not None and sel_model.hasSelection():
            if mode == -1:
                self._on_custom_row_selected(sel_model.selection(), proxy)
            else:
                self._on_row_selected(sel_model.selection(), proxy, mode=mode)
        else:
            self.detail_card.clear()
