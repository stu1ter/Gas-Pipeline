"""Окно CatBoost Алексея: прогноз, графики из его репозитория и таблица труб."""

from __future__ import annotations

from numbers import Real

import numpy as np
import pandas as pd
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg as FigureCanvas
from PyQt6.QtCore import QAbstractTableModel, QModelIndex, Qt
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import (
    QDialog, QFileDialog, QFrame, QHBoxLayout, QHeaderView, QLabel,
    QMessageBox, QPushButton, QScrollArea, QTableView, QTabWidget,
    QVBoxLayout, QWidget,
)

from models.catboost_volume import CatBoostVolumePredictor
from .catboost_figures import build_all_figures
from .theme import Palette, TAB_WIDGET_QSS, TABLE_QSS, APPLY_BUTTON_QSS


class ForecastTableModel(QAbstractTableModel):
    """Табличная модель с точным форматированием малых объёмов в м³."""

    def __init__(self, frame: pd.DataFrame):
        super().__init__()
        self._frame = frame.reset_index(drop=True).copy()
        self._headers = list(self._frame.columns)

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self._frame)

    def columnCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self._headers)

    def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole):
        if role != Qt.ItemDataRole.DisplayRole:
            return None
        if orientation == Qt.Orientation.Horizontal:
            return self._headers[section] if 0 <= section < len(self._headers) else None
        return str(section + 1)

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        row, col = index.row(), index.column()
        value = self._frame.iat[row, col]
        name = self._headers[col]

        if role == Qt.ItemDataRole.DisplayRole:
            if pd.isna(value):
                return ""
            if isinstance(value, (bool, np.bool_)):
                return "Да" if bool(value) else "Нет"
            if isinstance(value, Real) and not isinstance(value, bool):
                if "м³" in name:
                    return f"{float(value):.5e}"
                if name.endswith(", %"):
                    return f"{float(value):.2f}"
                if name.endswith(", м"):
                    return f"{float(value):,.1f}".replace(",", " ")
                return f"{float(value):.3f}"
            return str(value)

        if role == Qt.ItemDataRole.UserRole:
            return value

        if role == Qt.ItemDataRole.TextAlignmentRole:
            if isinstance(value, Real) or isinstance(value, (bool, np.bool_)):
                return int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            return int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)

        if role == Qt.ItemDataRole.ForegroundRole and name == "Отрицательный прогноз" and bool(value):
            return QColor(Palette.KPI_RED)

        return None

    def sort(self, column, order=Qt.SortOrder.AscendingOrder):
        if not 0 <= column < len(self._headers):
            return
        self.layoutAboutToBeChanged.emit()
        col = self._headers[column]
        self._frame = self._frame.sort_values(
            col, ascending=(order == Qt.SortOrder.AscendingOrder),
            kind="stable", na_position="last"
        ).reset_index(drop=True)
        self.layoutChanged.emit()


class CatBoostDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("CatBoost Алексея — прогноз объёма коррозии")
        self.resize(1500, 1000)
        self.setMinimumSize(1180, 800)
        self.setStyleSheet(f"background-color: {Palette.BG}; color: {Palette.TEXT};")

        self.service = CatBoostVolumePredictor()
        self.result = self.service.run()
        self.figures = build_all_figures(self.result)

        root = QVBoxLayout(self)
        root.setContentsMargins(14, 14, 14, 14)
        root.setSpacing(10)

        title = QLabel("Прогноз суммарного объёма коррозии на 2028 год")
        title.setStyleSheet(f"font-size: 19px; font-weight: 600; color: {Palette.TEXT};")
        root.addWidget(title)

        description = QLabel(
            "CatBoost Алексея. Модель обучена на признаках ВТД 2022 года для прогноза объёма 2025 года. "
            "Для сценария 2028 года в ту же модель подаются признаки ВТД 2025 года. "
            "Прогноз формируется на уровне трубы, а не отдельной аномалии."
        )
        description.setWordWrap(True)
        description.setStyleSheet(f"color: {Palette.TEXT_DIM}; font-size: 11px;")
        root.addWidget(description)

        root.addLayout(self._build_kpis())

        warning = QLabel(
            "Проверка OOF: на приложенной выборке простой ориентир «объём 2025 = объём 2022» "
            "оказался точнее CatBoost по MAE и RMSE. Прогноз на 2028 год следует считать сценарным, "
            "а не подтверждённым фактом. Отрицательные ответы модели не обнуляются."
        )
        warning.setWordWrap(True)
        warning.setStyleSheet(
            f"background: {Palette.PANEL_ALT}; color: {Palette.TEXT}; "
            f"border-left: 4px solid {Palette.KPI_ORANGE}; border-radius: 4px; "
            "padding: 9px 11px; font-size: 11px;"
        )
        root.addWidget(warning)

        self.tabs = QTabWidget()
        self.tabs.setStyleSheet(TAB_WIDGET_QSS)
        self.tabs.addTab(self._build_scroll_page([
            ("01_pipe_distribution", "Распределение труб"),
            ("07_feature_importance", "Важность признаков"),
        ]), "Данные и признаки")
        self.tabs.addTab(self._build_scroll_page([
            ("02_forecast_2028", "Профиль прогноза 2028"),
            ("03_compare_2025_vs_2028", "Сравнение 2025 и 2028"),
        ]), "Прогноз 2028")
        self.tabs.addTab(self._build_scroll_page([
            ("04_pred_vs_actual_kfold", "Факт и OOF-прогноз"),
            ("05_pred_vs_actual_readable", "Профиль факта и прогноза"),
            ("06_pred_vs_actual_strips", "Сравнение вдоль трубопровода"),
            ("08_validation_metrics", "Метрики и фолды"),
        ]), "Проверка 2025")
        self.tabs.addTab(self._build_table_page(), "Прогноз по трубам")
        root.addWidget(self.tabs, stretch=1)

        footer = QHBoxLayout()
        m = self.result.metrics
        footer_text = QLabel(
            f"Труб: {m['pipe_count']:,} · Деревьев: {m['tree_count']} · "
            f"Отрицательных прогнозов: {m['negative_predictions']} · "
            f"Суммарное изменение объёма (без постобработки): {m['sum_change_pct_raw']:+.2f}% · "
            "Совпадение с файлом Алексея: да"
        )
        footer_text.setWordWrap(True)
        footer_text.setStyleSheet(f"color: {Palette.TEXT_DIM}; font-size: 10px;")
        footer.addWidget(footer_text, stretch=1)

        export = QPushButton("Сохранить CSV")
        export.setCursor(Qt.CursorShape.PointingHandCursor)
        export.setFixedHeight(34)
        export.setStyleSheet(APPLY_BUTTON_QSS)
        export.clicked.connect(self._export_csv)
        footer.addWidget(export)

        close = QPushButton("Закрыть")
        close.setCursor(Qt.CursorShape.PointingHandCursor)
        close.setFixedHeight(34)
        close.setStyleSheet(APPLY_BUTTON_QSS)
        close.clicked.connect(self.accept)
        footer.addWidget(close)
        root.addLayout(footer)

    def _build_kpis(self):
        layout = QHBoxLayout()
        layout.setSpacing(8)
        m = self.result.metrics
        cat = m["catboost_oof"]
        base = m["baseline_2022_oof"]
        items = [
            ("Труб в прогнозе", f"{m['pipe_count']:,}", BLUE_KPI),
            ("OOF R² CatBoost", f"{cat['r2']:.3f}", Palette.KPI_PURPLE),
            ("MAE CatBoost", f"{cat['mae']:.2e} м³", Palette.KPI_ORANGE),
            ("MAE базового прогноза", f"{base['mae']:.2e} м³", Palette.KPI_BLUE),
        ]
        for label, value, accent in items:
            card = QFrame()
            card.setStyleSheet(
                f"QFrame {{ background: {Palette.PANEL}; border: 1px solid {Palette.BORDER}; "
                f"border-left: 4px solid {accent}; border-radius: 5px; }}"
            )
            v = QVBoxLayout(card)
            v.setContentsMargins(10, 7, 10, 8)
            title = QLabel(label)
            title.setStyleSheet(f"color: {Palette.TEXT_DIM}; font-size: 10px; border: 0;")
            number = QLabel(value)
            number.setStyleSheet(f"color: {Palette.TEXT}; font-size: 16px; font-weight: 600; border: 0;")
            v.addWidget(title)
            v.addWidget(number)
            layout.addWidget(card, stretch=1)
        return layout

    def _build_scroll_page(self, chart_specs):
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setStyleSheet(f"QScrollArea {{ background: {Palette.BG}; border: 0; }}")

        content = QWidget()
        content.setStyleSheet(f"background: {Palette.BG};")
        layout = QVBoxLayout(content)
        layout.setContentsMargins(6, 8, 6, 8)
        layout.setSpacing(14)
        for key, title_text in chart_specs:
            title = QLabel(title_text)
            title.setStyleSheet(f"font-size: 12px; font-weight: 600; color: {Palette.TEXT};")
            layout.addWidget(title)
            fig = self.figures[key]
            canvas = FigureCanvas(fig)
            canvas.setMinimumHeight(int(fig.get_figheight() * 92))
            canvas.draw_idle()
            layout.addWidget(canvas)
            separator = QFrame()
            separator.setFrameShape(QFrame.Shape.HLine)
            separator.setStyleSheet(f"color: {Palette.BORDER};")
            layout.addWidget(separator)
        layout.addStretch(1)
        scroll.setWidget(content)
        return scroll

    def _build_table_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(8, 8, 8, 8)
        intro = QLabel(
            "Одна строка — одна труба. Объём и прогноз приведены в м³. "
            "Отрицательные значения сохранены как исходный выход CatBoost и отмечены отдельно."
        )
        intro.setWordWrap(True)
        intro.setStyleSheet(f"color: {Palette.TEXT_DIM}; font-size: 10px;")
        layout.addWidget(intro)

        visible = self.result.forecast[[
            "Номер трубы", "Расстояние, м", "Объём 2025, м³",
            "Прогноз объёма 2028, м³", "Изменение, м³", "Изменение, %",
            "Отрицательный прогноз",
        ]].copy()
        table = QTableView()
        table.setModel(ForecastTableModel(visible))
        table.setSortingEnabled(True)
        table.setAlternatingRowColors(True)
        table.setStyleSheet(TABLE_QSS)
        table.verticalHeader().setVisible(False)
        table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        table.horizontalHeader().setStretchLastSection(True)
        layout.addWidget(table)
        return page

    def _export_csv(self):
        default_path = str(self.service.output_dir / "predictions_2028_catboost.csv")
        path, _ = QFileDialog.getSaveFileName(
            self, "Сохранить прогноз CatBoost", default_path, "CSV (*.csv)"
        )
        if not path:
            return
        try:
            self.result.forecast.to_csv(path, index=False, encoding="utf-8-sig", sep=";", decimal=",")
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "Ошибка сохранения", str(exc))
            return
        QMessageBox.information(self, "Экспорт", f"Прогноз сохранён:\n{path}")


BLUE_KPI = Palette.KPI_BLUE
