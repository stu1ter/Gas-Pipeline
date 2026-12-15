import numpy as np
import pandas as pd

from .base import PredictionModel


class CorrosionSpeedModel(PredictionModel):
    ASPECT = 8
    SEC_SIZE = 10
    SIDE = 4

    def __init__(self):
        self.name = "Модель Виктории"

    def predict(self, df: pd.DataFrame, region: str, target_year: int) -> pd.DataFrame:
        col_map = self._resolve_columns(df)
        if col_map is None:
            raise ValueError(
                "Модель требует колонки: Регион, Год обследования, Номер трубы, "
                "Характер аббр. (или Характер особенности), Глубина %, Толщина мм, Длина мм, Ширина мм"
            )

        reg_df = df[df[col_map["region"]] == region].copy()
        if reg_df.empty:
            return pd.DataFrame()

        for key in ["year", "depth", "thick", "length", "width"]:
            col = col_map[key]
            reg_df[col] = pd.to_numeric(
                reg_df[col].astype(str).str.replace(",", ".", regex=False),
                errors="coerce",
            )

        years = reg_df[col_map["year"]].dropna().unique()
        if len(years) < 2:
            return pd.DataFrame()

        latest_year = int(max(years))
        if target_year <= latest_year:
            return pd.DataFrame()

        prev_years = sorted([int(y) for y in years if y < latest_year])
        if not prev_years:
            return pd.DataFrame()
        prev_year = max(prev_years)

        latest_df = reg_df[reg_df[col_map["year"]] == latest_year].copy()
        prev_df = reg_df[reg_df[col_map["year"]] == prev_year].copy()

        latest_corr = self._filter_corrosion(latest_df, col_map["abbr"])
        prev_corr = self._filter_corrosion(prev_df, col_map["abbr"])

        if latest_corr.empty or prev_corr.empty:
            return pd.DataFrame()

        for d in (latest_corr, prev_corr):
            d["_depth_mm"] = d[col_map["thick"]] * d[col_map["depth"]] / 100.0
            d["_volume"] = d[col_map["length"]] * d[col_map["width"]] * d["_depth_mm"]

        latest_vol = latest_corr.groupby(col_map["pipe"])["_volume"].sum().rename("V_curr")
        prev_vol = prev_corr.groupby(col_map["pipe"])["_volume"].sum().rename("V_prev")

        pipes = pd.concat([prev_vol, latest_vol], axis=1, join="inner").reset_index()
        if pipes.empty:
            return pd.DataFrame()

        dt_hist = latest_year - prev_year
        pipes["V_speed"] = (pipes["V_curr"] - pipes["V_prev"]) / dt_hist
        pipes = pipes[pipes["V_speed"] >= 0].copy()
        if pipes.empty:
            return pd.DataFrame()

        pipes["_pipe_num"] = pd.to_numeric(pipes[col_map["pipe"]], errors="coerce")
        pipes = pipes.dropna(subset=["_pipe_num"]).sort_values("_pipe_num").reset_index(drop=True)

        if pipes.empty:
            return pd.DataFrame()

        pipes["_block"] = pipes.index // self.SEC_SIZE

        sections = (
            pipes.groupby("_block", as_index=False)
            .agg(
                V_prev=("V_prev", "sum"),
                V_curr=("V_curr", "sum"),
            )
            .sort_values("_block")
            .reset_index(drop=True)
        )

        sections["D_speed"] = (
            self._depth_from_volume(sections["V_curr"])
            - self._depth_from_volume(sections["V_prev"])
        ) / dt_hist

        raw_speeds = sections["D_speed"].to_numpy()
        n_blocks = len(raw_speeds)
        smooth_speeds = np.zeros(n_blocks, dtype=float)

        for i in range(n_blocks):
            left_start = max(0, i - self.SIDE)
            right_end = min(n_blocks, i + self.SIDE + 1)
            neighbors = [raw_speeds[j] for j in range(left_start, right_end) if j != i]

            if neighbors:
                smooth_speeds[i] = float(np.mean(neighbors))
            else:
                smooth_speeds[i] = float(raw_speeds[i])

        sections["D_speed_smooth"] = smooth_speeds

        pipe_to_speed = pipes[["_pipe_num", "_block"]].merge(
            sections[["_block", "D_speed_smooth"]],
            on="_block",
            how="left",
        )

        latest_df["_pipe_num"] = pd.to_numeric(latest_df[col_map["pipe"]], errors="coerce")
        latest_df = latest_df.merge(
            pipe_to_speed[["_pipe_num", "D_speed_smooth"]],
            on="_pipe_num",
            how="left",
        )

        fallback_speed = float(np.median(smooth_speeds)) if n_blocks > 0 else 0.0
        applied_speed = latest_df["D_speed_smooth"].fillna(fallback_speed)

        is_corr = self._corrosion_mask(latest_df, col_map["abbr"])
        dt_pred = target_year - latest_year

        hist_col_name = f"Глубина (ист. {latest_year}), %"
        latest_df[hist_col_name] = latest_df[col_map["depth"]]

        pred_depth = latest_df[col_map["depth"]].copy()
        pred_depth.loc[is_corr] = (
            latest_df.loc[is_corr, col_map["depth"]]
            + applied_speed.loc[is_corr] * dt_pred / latest_df.loc[is_corr, col_map["thick"]] * 100.0
        ).clip(0, 100)

        latest_df[col_map["depth"]] = pred_depth
        latest_df[col_map["year"]] = target_year

        latest_df = latest_df.drop(columns=["_pipe_num", "D_speed_smooth"], errors="ignore")
        return latest_df

    def _depth_from_volume(self, v: pd.Series) -> pd.Series:
        return (v.clip(lower=0) / (self.ASPECT ** 2)) ** (1.0 / 3.0)

    @staticmethod
    def _corrosion_mask(df: pd.DataFrame, abbr_col: str) -> pd.Series:
        s = df[abbr_col].astype(str).str.strip()
        if abbr_col == "Характер особенности":
            return s.str.lower().str.contains("коррозия", na=False)
        return s.str.upper() == "CORR"

    def _filter_corrosion(self, df: pd.DataFrame, abbr_col: str) -> pd.DataFrame:
        return df[self._corrosion_mask(df, abbr_col)].copy()

    def _resolve_columns(self, df: pd.DataFrame) -> dict | None:
        col_map = {}

        for key, candidates in {
            "region": ["Регион", "Регион_швы"],
            "year": ["Год обследования", "Год обследования_швы"],
            "pipe": ["Номер трубы", "Номер трубы_швы"],
            "depth": ["Глубина, %", "Глубина, %_аном"],
            "thick": ["Толщина, мм", "Толщина, мм_швы", "Толщина, мм_аном"],
            "length": ["Длина, мм", "Длина, мм_аном"],
            "width": ["Ширина, мм", "Ширина, мм_аном"],
        }.items():
            for c in candidates:
                if c in df.columns:
                    col_map[key] = c
                    break
            else:
                return None

        for c in ["Характер аббр.", "Характер аббр._аном"]:
            if c in df.columns:
                col_map["abbr"] = c
                break
        else:
            if "Характер особенности" in df.columns:
                col_map["abbr"] = "Характер особенности"
            else:
                return None

        return col_map

    # Проверка пространственной точности модели (тест на каждой 5-й трубе по 8 соседям)
    def validate(self, df: pd.DataFrame, region: str) -> pd.DataFrame:
        col_map = self._resolve_columns(df)
        if col_map is None:
            return pd.DataFrame()

        reg_df = df[df[col_map["region"]] == region].copy()
        if reg_df.empty:
            return pd.DataFrame()

        for key in ["year", "depth"]:
            col = col_map[key]
            reg_df[col] = pd.to_numeric(
                reg_df[col].astype(str).str.replace(",", ".", regex=False),
                errors="coerce",
            )

        years = sorted([int(y) for y in reg_df[col_map["year"]].dropna().unique()])
        if not years:
            return pd.DataFrame()

        latest_year = years[-1]
        latest_corr = self._filter_corrosion(reg_df[reg_df[col_map["year"]] == latest_year], col_map["abbr"])
        if latest_corr.empty:
            return pd.DataFrame()

        latest_pipes = latest_corr.groupby(col_map["pipe"])[col_map["depth"]].max().rename("D_fact").reset_index()
        latest_pipes["_pipe_num"] = pd.to_numeric(latest_pipes[col_map["pipe"]], errors="coerce")
        latest_pipes = latest_pipes.dropna(subset=["_pipe_num", "D_fact"]).sort_values("_pipe_num").reset_index(drop=True)
        if len(latest_pipes) < 5:
            return pd.DataFrame()

        n = len(latest_pipes)
        is_test = (latest_pipes.index % 5) == 0
        train_depths = latest_pipes["D_fact"].where(~is_test, np.nan).to_numpy()

        records = []
        for i in range(n):
            if not is_test[i]:
                continue

            left_n = [train_depths[j] for j in range(i - 1, -1, -1) if not np.isnan(train_depths[j])][: self.SIDE]
            right_n = [train_depths[j] for j in range(i + 1, n) if not np.isnan(train_depths[j])][: self.SIDE]
            neighbors = left_n + right_n
            if not neighbors:
                continue

            pred_pct = float(np.mean(neighbors))
            fact_pct = float(latest_pipes.loc[i, "D_fact"])

            records.append({
                "block_id": int(latest_pipes.loc[i, "_pipe_num"]),
                "fact_pct": round(fact_pct, 1),
                "pred_pct": round(pred_pct, 1),
                "abs_err": abs(pred_pct - fact_pct),
                "latest_year": latest_year,
            })

        return pd.DataFrame(records)
