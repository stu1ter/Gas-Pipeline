from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from .base import PredictionModel


class CatBoostCorrosionModel(PredictionModel):
    """Модель прогнозирования коррозии на базе сохранённой CatBoostRegressor."""

    # Исходный шаг модели Алексея: переход 2022 -> 2025 (3 года)
    MODEL_HORIZON_YEARS: float = 3.0

    # Маппинг агрегированных признаков последнего года в имена признаков модели
    FEATURE_RENAME: dict[str, str] = {
        "volume_latest": "volume_2022",
        "n_anom_latest": "n_anom_2022",
        "max_depth_latest": "max_depth_2022",
        "mean_depth_latest": "mean_depth_2022",
        "total_area_latest": "total_area_2022",
        "mean_area_per_anom_latest": "mean_area_per_anom_2022",
        "std_depth_latest": "std_depth_2022",
        "mean_volume_per_anom_latest": "mean_volume_per_anom",
    }

    def __init__(self, model_path: Path | None = None):
        self.name = "Модель Алексея"
        default_path = (
            Path(__file__).resolve().parent / "weights" / "catboost_volume_2025.cbm"
        )
        self.model_path = Path(model_path) if model_path is not None else default_path
        self._model = None
        self._predict_cache: dict[tuple[str, int, int], pd.DataFrame] = {}

    def _get_model(self):
        if self._model is not None:
            return self._model

        if not self.model_path.exists():
            raise FileNotFoundError(f"Файл модели CatBoost не найден: {self.model_path}")

        try:
            from catboost import CatBoostRegressor
        except ImportError as exc:
            raise RuntimeError(
                "Не установлен пакет catboost. Выполните: pip install catboost"
            ) from exc

        model = CatBoostRegressor()
        model.load_model(str(self.model_path))
        self._model = model
        return self._model

    @staticmethod
    def _to_numeric(series: pd.Series) -> pd.Series:
        if pd.api.types.is_numeric_dtype(series):
            return pd.to_numeric(series, errors="coerce")
        cleaned = series.astype(str).str.replace(",", ".", regex=False).str.strip()
        return pd.to_numeric(cleaned, errors="coerce")

    @staticmethod
    def _resolve_columns(df: pd.DataFrame) -> dict[str, str] | None:
        candidates_map = {
            "region": ["Регион", "Регион_швы"],
            "year": ["Год обследования", "Год обследования_швы"],
            "pipe": ["Номер трубы", "Номер трубы_швы"],
            "distance": ["Расстояние, м", "Расстояние, м_аном", "Расстояние, м_швы"],
            "depth": ["Глубина, %", "Глубина, %_аном"],
            "thick": ["Толщина, мм", "Толщина, мм_швы", "Толщина, мм_аном"],
            "diameter": ["Диаметр, мм", "Диаметр, мм_швы", "Диаметр, мм_аном"],
            "length": ["Длина, мм", "Длина, мм_аном"],
            "width": ["Ширина, мм", "Ширина, мм_аном"],
        }

        resolved: dict[str, str] = {}
        for key, cols in candidates_map.items():
            for col in cols:
                if col in df.columns:
                    resolved[key] = col
                    break

        required = {"region", "year", "pipe", "depth", "thick", "length", "width"}
        if not required.issubset(resolved):
            return None

        if "Характер аббр." in df.columns:
            resolved["abbr"] = "Характер аббр."
        elif "Характер аббр._аном" in df.columns:
            resolved["abbr"] = "Характер аббр._аном"
        elif "Характер особенности" in df.columns:
            resolved["abbr"] = "Характер особенности"
        else:
            return None

        return resolved

    @staticmethod
    def _corrosion_mask(df: pd.DataFrame, abbr_col: str) -> pd.Series:
        s = df[abbr_col].astype(str).str.strip()
        if abbr_col == "Характер особенности":
            return s.str.lower().str.contains("коррозия", na=False)
        return s.str.upper() == "CORR"

    def _build_pipe_features(
        self, latest_df: pd.DataFrame, col_map: dict[str, str]
    ) -> pd.DataFrame:
        pipe_series = latest_df[col_map["pipe"]].astype("string").str.strip()
        valid_mask = pipe_series.notna() & (pipe_series != "")
        work = latest_df.loc[valid_mask].copy()
        work["_pipe_key"] = pipe_series.loc[valid_mask]

        for key in ("distance", "depth", "thick", "diameter", "length", "width"):
            col = col_map.get(key)
            if col and col in work.columns:
                work[f"_{key}"] = self._to_numeric(work[col])
            else:
                work[f"_{key}"] = np.nan

        if work["_diameter"].isna().all():
            work["_diameter"] = 1020.0

        if work["_distance"].isna().all():
            work["_distance"] = 0.0

        is_corr = self._corrosion_mask(work, col_map["abbr"])
        corr = work.loc[is_corr].copy()

        # Объём и площадь дефекта в м³ и м² (L, W, T переводятся из мм в м)
        corr["_vol_m3"] = (
            (corr["_length"] / 1000.0)
            * (corr["_width"] / 1000.0)
            * ((corr["_thick"] / 1000.0) * (corr["_depth"] / 100.0))
        ).clip(lower=0.0)
        corr["_area_m2"] = ((corr["_length"] / 1000.0) * (corr["_width"] / 1000.0)).clip(lower=0.0)
        corr["_depth_sq"] = corr["_depth"] ** 2

        pipe_meta = work.groupby("_pipe_key", as_index=False, sort=False).agg(
            distance_m=("_distance", "first"),
            wall_thickness_mm=("_thick", "first"),
            diameter_mm=("_diameter", "first"),
        )

        if corr.empty:
            agg = pd.DataFrame({"_pipe_key": pipe_meta["_pipe_key"]})
            agg["volume_latest"] = 0.0
            agg["n_anom_latest"] = 0.0
            agg["max_depth_latest"] = 0.0
            agg["mean_depth_latest"] = 0.0
            agg["std_depth_latest"] = 0.0
            agg["total_area_latest"] = 0.0
            agg["mean_area_per_anom_latest"] = 0.0
            agg["mean_volume_per_anom_latest"] = 0.0
        else:
            grouped = corr.groupby("_pipe_key", as_index=False, sort=False).agg(
                volume_latest=("_vol_m3", "sum"),
                n_anom_latest=("_depth", "count"),
                max_depth_latest=("_depth", "max"),
                _depth_sum=("_depth", "sum"),
                _depth_sq_sum=("_depth_sq", "sum"),
                total_area_latest=("_area_m2", "sum"),
            )
            cnt = grouped["n_anom_latest"].replace(0, np.nan)
            mean_d = (grouped["_depth_sum"] / cnt).fillna(0.0)
            var_d = ((grouped["_depth_sq_sum"] / cnt) - (mean_d**2)).clip(lower=0.0).fillna(0.0)

            agg = pd.DataFrame(
                {
                    "_pipe_key": grouped["_pipe_key"],
                    "volume_latest": grouped["volume_latest"],
                    "n_anom_latest": grouped["n_anom_latest"],
                    "max_depth_latest": grouped["max_depth_latest"],
                    "mean_depth_latest": mean_d,
                    "std_depth_latest": np.sqrt(var_d),
                    "total_area_latest": grouped["total_area_latest"],
                    "mean_area_per_anom_latest": (grouped["total_area_latest"] / cnt).fillna(0.0),
                    "mean_volume_per_anom_latest": (grouped["volume_latest"] / cnt).fillna(0.0),
                }
            )

        feats = pipe_meta.merge(agg, on="_pipe_key", how="left")
        fill_zeros = [
            "volume_latest",
            "n_anom_latest",
            "max_depth_latest",
            "mean_depth_latest",
            "std_depth_latest",
            "total_area_latest",
            "mean_area_per_anom_latest",
            "mean_volume_per_anom_latest",
        ]
        for col in fill_zeros:
            feats[col] = pd.to_numeric(feats[col], errors="coerce").fillna(0.0)

        feats["distance_m"] = pd.to_numeric(feats["distance_m"], errors="coerce").fillna(0.0)
        feats["wall_thickness_mm"] = pd.to_numeric(feats["wall_thickness_mm"], errors="coerce")
        feats["diameter_mm"] = pd.to_numeric(feats["diameter_mm"], errors="coerce").fillna(1020.0)

        return feats.rename(columns=self.FEATURE_RENAME)

    def _predict_pipe_scales(
        self, latest_df: pd.DataFrame, col_map: dict[str, str], target_year: int, latest_year: int
    ) -> tuple[pd.DataFrame, dict[str, float]]:
        model = self._get_model()
        model_features = list(getattr(model, "feature_names_", []) or [])
        if not model_features:
            raise ValueError("В сохранённой модели CatBoost отсутствует список feature_names_")

        pipe_feats = self._build_pipe_features(latest_df, col_map)
        if pipe_feats.empty:
            return pipe_feats, {}

        X = pd.DataFrame(index=pipe_feats.index)
        for feat in model_features:
            if feat in pipe_feats.columns:
                X[feat] = pd.to_numeric(pipe_feats[feat], errors="coerce")
            else:
                X[feat] = 0.0

        for col in X.columns:
            if X[col].isna().any():
                med = X[col].median()
                X[col] = X[col].fillna(0.0 if pd.isna(med) else float(med))

        raw_pred_vol = np.asarray(model.predict(X), dtype=float)
        curr_vol = pipe_feats["volume_2022"].to_numpy(dtype=float)

        pred_vol = np.maximum(np.maximum(raw_pred_vol, 0.0), curr_vol)

        dt_pred = float(target_year - latest_year)
        horizon_scale = dt_pred / self.MODEL_HORIZON_YEARS
        scaled_vol = curr_vol + (pred_vol - curr_vol) * horizon_scale

        with np.errstate(divide="ignore", invalid="ignore"):
            ratio = np.where(curr_vol > 0.0, scaled_vol / curr_vol, 1.0)
        depth_scale = np.where(np.isfinite(ratio) & (ratio > 1.0), np.cbrt(ratio), 1.0)

        scale_by_pipe = dict(zip(pipe_feats["_pipe_key"], depth_scale))
        return pipe_feats, scale_by_pipe

    def predict(self, df: pd.DataFrame, region: str, target_year: int) -> pd.DataFrame:
        col_map = self._resolve_columns(df)
        if col_map is None:
            raise ValueError(
                "Модель CatBoost требует столбцы: Регион, Год обследования, Номер трубы, "
                "Характер особенности (или Характер аббр.), Глубина, %, Толщина, мм, Длина, мм, Ширина, мм"
            )

        reg_df = df[df[col_map["region"]] == region]
        if reg_df.empty:
            return pd.DataFrame()

        years_num = self._to_numeric(reg_df[col_map["year"]])
        valid_years = sorted({int(y) for y in years_num.dropna().unique()})
        if not valid_years:
            return pd.DataFrame()

        latest_year = max(valid_years)
        if target_year <= latest_year:
            return pd.DataFrame()

        cache_key = (str(region), int(target_year), int(latest_year))
        cached = self._predict_cache.get(cache_key)
        if cached is not None:
            return cached.copy()

        latest_df = reg_df.loc[years_num == latest_year].copy()
        if latest_df.empty:
            return pd.DataFrame()

        _, scale_by_pipe = self._predict_pipe_scales(latest_df, col_map, target_year, latest_year)

        depth_col = col_map["depth"]
        current_depth = self._to_numeric(latest_df[depth_col])
        hist_col_name = f"Глубина (ист. {latest_year}), %"
        latest_df[hist_col_name] = current_depth

        pipe_keys = latest_df[col_map["pipe"]].astype("string").str.strip()
        row_scales = pipe_keys.map(scale_by_pipe).fillna(1.0).to_numpy(dtype=float)
        is_corr = self._corrosion_mask(latest_df, col_map["abbr"]).to_numpy()

        updated_depth = current_depth.to_numpy(dtype=float).copy()
        mask_update = is_corr & np.isfinite(updated_depth)
        updated_depth[mask_update] = np.clip(
            updated_depth[mask_update] * row_scales[mask_update],
            0.0,
            100.0,
        )

        latest_df[depth_col] = pd.Series(updated_depth, index=latest_df.index)
        latest_df[col_map["year"]] = target_year

        self._predict_cache[cache_key] = latest_df.copy()
        return latest_df

def validate(self, df: pd.DataFrame, region: str) -> pd.DataFrame:
        col_map = self._resolve_columns(df)
        if col_map is None:
            return pd.DataFrame()

        reg_df = df[df[col_map["region"]] == region]
        if reg_df.empty:
            return pd.DataFrame()

        years_num = self._to_numeric(reg_df[col_map["year"]])
        valid_years = sorted({int(y) for y in years_num.dropna().unique()})
        if not valid_years:
            return pd.DataFrame()

        latest_year = max(valid_years)
        latest_df = reg_df.loc[years_num == latest_year].copy()
        if latest_df.empty:
            return pd.DataFrame()

        target_year = latest_year + int(round(self.MODEL_HORIZON_YEARS))
        pipe_feats, scale_by_pipe = self._predict_pipe_scales(
            latest_df, col_map, target_year, latest_year
        )
        if pipe_feats.empty:
            return pd.DataFrame()

        fact_all = pd.to_numeric(pipe_feats["max_depth_2022"], errors="coerce").fillna(0.0)
        scales_all = (
            pipe_feats["_pipe_key"]
            .map(scale_by_pipe)
            .fillna(1.0)
            .to_numpy(dtype=float)
        )
        pred_all = np.clip(fact_all.to_numpy(dtype=float) * scales_all, 0.0, 100.0)

        active_mask = (fact_all.to_numpy(dtype=float) > 0.0) | (pred_all > 0.0)
        fact_active = fact_all.to_numpy(dtype=float)[active_mask]
        pred_active = pred_all[active_mask]

        if len(fact_active) == 0:
            return pd.DataFrame()

        step = max(1, len(fact_active) // 25)
        fact_pct = fact_active[::step]
        pred_pct = pred_active[::step]
        abs_err = np.abs(pred_pct - fact_pct)

        return pd.DataFrame(
            {
                "fact_pct": fact_pct,
                "pred_pct": pred_pct,
                "abs_err": abs_err,
                "latest_year": latest_year,
            }
        )
