# type: ignore
from typing import ClassVar

import pandas as pd


# Расчет ключевых показателей, подготовка данных для графиков и таблицы
class AnalyticsEngine:

    LOC_MAP: ClassVar[dict[str, str]] = {
        "EXT": "Внешний (EXT)",
        "INT": "Внутренний (INT)",
        "MID": "В теле металла (MID)",
    }

    def __init__(self, df: pd.DataFrame):
        self.df = df.copy()

    # Фильтрация данных
    def filter_data(self, filters: dict) -> pd.DataFrame:
        filtered_df = self.df.copy()
        for col, val in filters.items():
            if col in filtered_df.columns and val and val != "Все":
                filtered_df = filtered_df[filtered_df[col] == val]
        return filtered_df

    # Вычисление ключевых показателей
    def get_kpis(self) -> dict:
        if self.df.empty:
            return {"total": 0, "pipes_replacement": 0, "max_depth": 0.0, "unique_defects": 0}

        total = len(self.df)

        if "Глубина, %" in self.df.columns:
            max_depth = float(pd.to_numeric(self.df["Глубина, %"], errors="coerce").max())
        else:
            max_depth = 0.0

        unique_defects = (
            int(self.df["Характер особенности"].nunique())
            if "Характер особенности" in self.df.columns
            else 0
        )

        if "Опасность" in self.df.columns and "Номер трубы" in self.df.columns:
            pipes_replacement = int(
                self.df[self.df["Опасность"] == "(a)"]["Номер трубы"].nunique()
            )
        else:
            pipes_replacement = 0

        return {
            "total": total,
            "pipes_replacement": pipes_replacement,
            "max_depth": round(max_depth, 1) if pd.notna(max_depth) else 0.0,
            "unique_defects": unique_defects,
        }

    # Подготовка данных для круговой диаграммы
    def get_defect_types_chart_data(self) -> pd.Series:
        if self.df.empty or "Характер особенности" not in self.df.columns:
            return pd.Series(dtype=int)

        return self.df["Характер особенности"].value_counts()

    # Подготовка данных для диаграммы классов опасности
    def get_danger_classes_data(self) -> dict:
        if self.df.empty or "Опасность" not in self.df.columns:
            return {"(a)": 0, "(b)": 0, "(c)": 0}

        counts = self.df["Опасность"].value_counts()

        return {
            "(a)": int(counts.get("(a)", 0)),
            "(b)": int(counts.get("(b)", 0)),
            "(c)": int(counts.get("(c)", 0)),
        }

    # Подготовка данных для графика концентрации по расстоянию
    def get_distance_chart_data(self) -> list:
        if self.df.empty or "Расстояние, м" not in self.df.columns:
            return []

        return self.df["Расстояние, м"].dropna().tolist()

    # Возвращает профиль максимальной глубины (история vs прогноз) по длине трубопровода.
    def get_depth_profile_data(self, bins: int = 30) -> pd.DataFrame:
        hist_cols = [c for c in self.df.columns if str(c).startswith("Глубина (ист.")]
        if self.df.empty or not hist_cols or not {"Расстояние, м", "Глубина, %"}.issubset(self.df.columns):
            return pd.DataFrame()

        hist_col = hist_cols[0]
        valid = self.df.dropna(subset=["Расстояние, м", "Глубина, %", hist_col]).copy()
        if valid.empty:
            return pd.DataFrame()

        if "Характер особенности" in valid.columns:
            corr_mask = valid["Характер особенности"].astype(str).str.lower().str.contains("коррозия", na=False)
            if corr_mask.any():
                valid = valid[corr_mask]

        min_dist = float(valid["Расстояние, м"].min())
        max_dist = float(valid["Расстояние, м"].max())

        if max_dist <= min_dist:
            return pd.DataFrame({
                "x_start": [min_dist],
                "x_end": [max_dist],
                "dist_mid_km": [round(min_dist / 1000.0, 2)],
                "dist_start_km": [round(min_dist / 1000.0, 1)],
                "dist_end_km": [round(max_dist / 1000.0, 1)],
                "hist_max": [float(valid[hist_col].max())],
                "pred_max": [float(valid["Глубина, %"].max())],
            })

        valid["_bin"] = pd.cut(valid["Расстояние, м"], bins=bins, include_lowest=True)

        grouped = (
            valid.groupby("_bin", observed=True)
            .agg(
                hist_max=(hist_col, "max"),
                pred_max=("Глубина, %", "max"),
            )
            .reset_index()
        )

        grouped["x_start"] = grouped["_bin"].apply(lambda x: max(0.0, float(x.left)))
        grouped["x_end"] = grouped["_bin"].apply(lambda x: float(x.right))
        grouped["dist_start_km"] = grouped["x_start"].apply(lambda x: round(x / 1000.0, 1))
        grouped["dist_end_km"] = grouped["x_end"].apply(lambda x: round(x / 1000.0, 1))
        grouped["dist_mid_km"] = grouped["_bin"].apply(lambda x: round(max(0.0, float(x.mid)) / 1000.0, 2))

        return grouped.drop(columns=["_bin"]).dropna().reset_index(drop=True)

    # Получает данные по конкретному диапазону расстояний
    def get_data_by_distance_range(self, x_start: float, x_end: float) -> pd.DataFrame:
        if self.df.empty or "Расстояние, м" not in self.df.columns:
            return pd.DataFrame()

        mask = (self.df["Расстояние, м"] >= x_start) & (self.df["Расстояние, м"] < x_end)
        return self.df[mask]

    # Подготовка данных для таблицы
    def get_table_data(self, mode: int) -> pd.DataFrame:
        if self.df.empty:
            return pd.DataFrame()

        if mode == 0:
            if "Глубина, %" in self.df.columns:
                display = self.df.sort_values(by="Глубина, %", ascending=False, na_position="last")
            else:
                display = self.df.copy()

            hist_cols = [c for c in display.columns if str(c).startswith("Глубина (ист.")]
            visible_cols = [
                "Номер трубы",
                "Расстояние, м",
                "Глубина, %",
                *hist_cols,
                "Характер особенности",
                "Расположение",
                "Опасность",
            ]
            visible_cols = [c for c in visible_cols if c in display.columns]
            other_cols = [c for c in display.columns if c not in visible_cols]
            return display[visible_cols + other_cols].reset_index(drop=True)

        if "Номер трубы" not in self.df.columns:
            return pd.DataFrame()

        valid = self.df.dropna(subset=["Номер трубы"])
        if valid.empty:
            return pd.DataFrame()

        if "Опасность" in valid.columns:
            grouped = valid.groupby("Номер трубы").agg(
                total=("Номер трубы", "size"),
                count_a=("Опасность", lambda x: (x == "(a)").sum()),
                count_b=("Опасность", lambda x: (x == "(b)").sum()),
                count_c=("Опасность", lambda x: (x == "(c)").sum()),
            ).reset_index()
        else:
            grouped = valid.groupby("Номер трубы").agg(
                total=("Номер трубы", "size"),
            ).reset_index()
            grouped["count_a"] = 0
            grouped["count_b"] = 0
            grouped["count_c"] = 0

        grouped.rename(columns={
            "total": "Кол-во дефектов",
            "count_a": "Класс (a)",
            "count_b": "Класс (b)",
            "count_c": "Класс (c)",
        }, inplace=True)

        grouped = grouped.sort_values(
            by=["Класс (a)", "Класс (b)", "Класс (c)", "Кол-во дефектов"],
            ascending=[False, False, False, False],
        )

        return grouped.reset_index(drop=True)

    # Получение общей информации по конкретной трубе
    def get_pipe_details(self, pipe_number: str) -> dict:
        if "Номер трубы" not in self.df.columns:
            return {}

        pipe_df = self.df[self.df["Номер трубы"].astype(str) == str(pipe_number)]
        if pipe_df.empty:
            return {}

        first_row = pipe_df.iloc[0]

        has_hazard_col = "Опасность" in pipe_df.columns
        has_depth_col = "Глубина, %" in pipe_df.columns
        details = {
            "Номер трубы": str(pipe_number),
            "Регион": first_row.get("Регион", "Нет данных"),
            "Год обследования": first_row.get("Год обследования"),
            "Всего дефектов": len(pipe_df),
            "Макс. глубина, %": pipe_df["Глубина, %"].max() if has_depth_col else pd.NA,
            "Класс (a)": len(pipe_df[pipe_df["Опасность"] == "(a)"]) if has_hazard_col else 0,
            "Класс (b)": len(pipe_df[pipe_df["Опасность"] == "(b)"]) if has_hazard_col else 0,
            "Класс (c)": len(pipe_df[pipe_df["Опасность"] == "(c)"]) if has_hazard_col else 0,
        }

        if "Длина трубы, м" in pipe_df.columns:
            details["Длина трубы, м"] = first_row["Длина трубы, м"]
        if "Толщина, мм" in pipe_df.columns:
            details["Толщина, мм"] = first_row["Толщина, мм"]

        for k, v in details.items():
            if pd.isna(v):
                details[k] = "Нет данных"
            elif isinstance(v, float):
                if k == "Год обследования":
                    details[k] = str(int(v))
                else:
                    details[k] = round(v, 2)

        return details
