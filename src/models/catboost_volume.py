"""Сервис основной CatBoost-модели Алексея: прогноз суммарного объёма коррозии."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import json

import numpy as np
import pandas as pd


FEATURE_RENAME = {
    "volume_2025": "volume_2022",
    "n_anom_2025": "n_anom_2022",
    "max_depth_2025": "max_depth_2022",
    "mean_depth_2025": "mean_depth_2022",
    "total_area_2025": "total_area_2022",
    "mean_area_per_anom_2025": "mean_area_per_anom_2022",
    "std_depth_2025": "std_depth_2022",
    "mean_volume_per_anom_2025": "mean_volume_per_anom",
}


@dataclass
class CatBoostResult:
    forecast: pd.DataFrame
    history: pd.DataFrame
    validation: pd.DataFrame
    feature_importance: pd.DataFrame
    metrics: dict
    fold_metrics: pd.DataFrame
    model_features: list[str]
    model_params: dict


class CatBoostVolumePredictor:
    """Загружает сохранённую модель, проверяет входы и строит прогноз на 2028 год."""

    def __init__(self, project_root: Path | None = None):
        self.project_root = project_root or Path(__file__).resolve().parents[2]
        self.data_dir = self.project_root / "data" / "catboost"
        self.model_path = self.data_dir / "models" / "catboost_volume_2025.cbm"
        self.data_path = self.data_dir / "pipe_corrosion_volumes_growth_v3.csv"
        self.validation_path = self.data_dir / "predictions_kfold.csv"
        self.reference_path = self.data_dir / "predictions_2028_alexey_reference.csv"
        self.output_dir = self.project_root / "outputs" / "catboost"

    @staticmethod
    def _metrics(y_true: pd.Series, y_pred: pd.Series) -> dict:
        y = pd.to_numeric(y_true, errors="coerce").to_numpy(dtype=float)
        p = pd.to_numeric(y_pred, errors="coerce").to_numpy(dtype=float)
        valid = np.isfinite(y) & np.isfinite(p)
        y, p = y[valid], p[valid]
        if not len(y):
            return {"n": 0, "mae": np.nan, "rmse": np.nan, "r2": np.nan}
        mae = float(np.mean(np.abs(y - p)))
        rmse = float(np.sqrt(np.mean((y - p) ** 2)))
        denom = float(np.sum((y - y.mean()) ** 2))
        r2 = float(1 - np.sum((y - p) ** 2) / denom) if denom > 0 else np.nan
        return {"n": int(len(y)), "mae": mae, "rmse": rmse, "r2": r2}

    @staticmethod
    def _fold_metrics(validation: pd.DataFrame) -> pd.DataFrame:
        """Восстанавливает границы пяти последовательных тестовых блоков по distance_m."""
        ordered = validation.sort_values("distance_m").reset_index(drop=True).copy()
        n = len(ordered)
        fold_size = n // 5
        records = []
        for fold in range(5):
            start = fold * fold_size
            end = start + fold_size if fold < 4 else n
            part = ordered.iloc[start:end]
            cat = CatBoostVolumePredictor._metrics(part["volume_2025"], part["volume_2025_pred"])
            baseline = CatBoostVolumePredictor._metrics(part["volume_2025"], part["volume_2022"])
            records.append({
                "Фолд": fold + 1,
                "Труб": len(part),
                "Расстояние от, м": float(part["distance_m"].min()),
                "Расстояние до, м": float(part["distance_m"].max()),
                "CatBoost MAE, м³": cat["mae"],
                "CatBoost RMSE, м³": cat["rmse"],
                "CatBoost R²": cat["r2"],
                "База MAE, м³": baseline["mae"],
                "База RMSE, м³": baseline["rmse"],
                "База R²": baseline["r2"],
            })
        return pd.DataFrame(records)

    def run(self) -> CatBoostResult:
        # Эталонный прогноз Алексея нужен только для дополнительной сверки,
        # но не требуется для запуска модели и построения дашборда.
        required_files = [self.model_path, self.data_path, self.validation_path]
        missing_files = [path for path in required_files if not path.exists()]
        if missing_files:
            raise FileNotFoundError("Не найдены обязательные файлы CatBoost:\n" + "\n".join(map(str, missing_files)))

        try:
            from catboost import CatBoostRegressor
        except ImportError as exc:
            raise RuntimeError("Установите зависимости: pip install -r requirements.txt") from exc

        model = CatBoostRegressor()
        model.load_model(str(self.model_path))
        raw = pd.read_csv(self.data_path)
        validation = pd.read_csv(self.validation_path)
        reference = pd.read_csv(self.reference_path) if self.reference_path.exists() else None

        if raw["pipe_id"].astype(str).duplicated().any():
            raise ValueError("В таблице признаков повторяются pipe_id")
        if len(raw) != 2048:
            raise ValueError(f"Ожидалось 2 048 труб из выборки Алексея, найдено {len(raw)}")
        if "relative_growth" in raw and not (pd.to_numeric(raw["relative_growth"], errors="coerce") >= 1).all():
            raise ValueError("В обучающей выборке найдены трубы с relative_growth < 1")

        feature_cols_2025 = [
            "pipe_id", "distance_m", "wall_thickness_mm", "diameter_mm",
            "volume_2025", "n_anom_2025", "max_depth_2025", "mean_depth_2025",
            "total_area_2025", "mean_area_per_anom_2025", "std_depth_2025",
            "mean_volume_per_anom_2025",
        ]
        absent = [col for col in feature_cols_2025 if col not in raw.columns]
        if absent:
            raise ValueError(f"В pipe_corrosion_volumes_growth_v3.csv отсутствуют признаки: {absent}")

        features = raw[feature_cols_2025].copy().rename(columns=FEATURE_RENAME)
        model_features = list(model.feature_names_)
        missing_features = [name for name in model_features if name not in features.columns]
        if missing_features:
            raise ValueError(f"Сохранённая модель ожидает отсутствующие признаки: {missing_features}")
        X = features[model_features].apply(pd.to_numeric, errors="coerce")
        if X.isna().any().any():
            bad = X.columns[X.isna().any()].tolist()
            raise ValueError(f"Входные признаки содержат пропуски: {bad}")

        forecast_values = model.predict(X)
        forecast = pd.DataFrame({
            "Номер трубы": raw["pipe_id"].astype(str),
            "Расстояние, м": pd.to_numeric(raw["distance_m"], errors="coerce"),
            "Объём 2025, м³": pd.to_numeric(raw["volume_2025"], errors="coerce"),
            "Прогноз объёма 2028, м³": forecast_values,
        })
        forecast["Изменение, м³"] = forecast["Прогноз объёма 2028, м³"] - forecast["Объём 2025, м³"]
        forecast["Изменение, %"] = (
            forecast["Изменение, м³"] / forecast["Объём 2025, м³"].replace(0, np.nan) * 100
        )
        forecast["Отрицательный прогноз"] = forecast["Прогноз объёма 2028, м³"] < 0
        forecast = forecast.sort_values("Расстояние, м").reset_index(drop=True)

        # Исторические фактические показатели Алексея: ВТД 2022 и 2025 годов.
        history = pd.DataFrame({
            "Номер трубы": raw["pipe_id"].astype(str),
            "Расстояние, м": pd.to_numeric(raw["distance_m"], errors="coerce"),
            "Аномалий 2022, шт": pd.to_numeric(raw["n_anom_2022"], errors="coerce"),
            "Макс. глубина 2022, %": pd.to_numeric(raw["max_depth_2022"], errors="coerce"),
            "Объём 2022, м³": pd.to_numeric(raw["volume_2022"], errors="coerce"),
            "Аномалий 2025, шт": pd.to_numeric(raw["n_anom_2025"], errors="coerce"),
            "Макс. глубина 2025, %": pd.to_numeric(raw["max_depth_2025"], errors="coerce"),
            "Объём 2025, м³": pd.to_numeric(raw["volume_2025"], errors="coerce"),
            "Изменение объёма 2022–2025, м³": pd.to_numeric(raw["delta_volume_m3"], errors="coerce"),
            "Изменение объёма 2022–2025, %": (
                (pd.to_numeric(raw["volume_2025"], errors="coerce")
                 / pd.to_numeric(raw["volume_2022"], errors="coerce").replace(0, np.nan) - 1) * 100
            ),
        }).sort_values("Расстояние, м").reset_index(drop=True)

        validation_required = {"pipe_id", "distance_m", "volume_2022", "volume_2025", "volume_2025_pred"}
        missing_validation = validation_required - set(validation.columns)
        if missing_validation:
            raise ValueError(f"В predictions_kfold.csv нет колонок: {sorted(missing_validation)}")
        if validation["pipe_id"].astype(str).duplicated().any() or len(validation) != len(raw):
            raise ValueError("OOF-таблица должна содержать ровно одну строку на каждую из 2 048 труб")
        if set(validation["pipe_id"].astype(str)) != set(raw["pipe_id"].astype(str)):
            raise ValueError("ID труб в OOF-таблице и прогнозной выборке не совпадают")
        validation = validation.sort_values("distance_m").reset_index(drop=True)

        max_ref_diff = None
        reference_match = None
        if reference is not None:
            reference_required = {"pipe_id", "volume_2028_pred"}
            if not reference_required.issubset(reference.columns):
                raise ValueError("Эталонный predictions_2028.csv имеет неожиданный формат")
            reference = reference.rename(columns={"volume_2028_pred": "Прогноз Алексея, м³"})
            comparison = forecast.merge(reference[["pipe_id", "Прогноз Алексея, м³"]],
                                        left_on="Номер трубы", right_on="pipe_id",
                                        how="left", validate="one_to_one")
            max_ref_diff = float(np.nanmax(np.abs(
                comparison["Прогноз объёма 2028, м³"] - comparison["Прогноз Алексея, м³"]
            )))
            if comparison["Прогноз Алексея, м³"].isna().any() or max_ref_diff > 1e-10:
                raise ValueError(f"Прогноз не совпал с файлом Алексея; максимальное расхождение {max_ref_diff:.3e}")
            reference_match = True

        catboost_metrics = self._metrics(validation["volume_2025"], validation["volume_2025_pred"])
        baseline_metrics = self._metrics(validation["volume_2025"], validation["volume_2022"])
        total_2025 = float(forecast["Объём 2025, м³"].sum())
        total_2028 = float(forecast["Прогноз объёма 2028, м³"].sum())
        params = model.get_all_params()
        importance = pd.DataFrame({
            "Признак": model_features,
            "Важность, %": model.get_feature_importance(),
        }).sort_values("Важность, %", ascending=False).reset_index(drop=True)
        fold_metrics = self._fold_metrics(validation)

        mae_improvement_baseline = (1 - baseline_metrics["mae"] / catboost_metrics["mae"]) * 100
        rmse_improvement_baseline = (1 - baseline_metrics["rmse"] / catboost_metrics["rmse"]) * 100
        metrics = {
            "pipe_count": int(len(forecast)),
            "source_anomaly_rows": 16227,
            "pipes_both_years": 2366,
            "pipes_selected_relative_growth_ge_1": 2048,
            "selection_rule": "relative_growth = volume_2025 / volume_2022 >= 1",
            "catboost_oof": catboost_metrics,
            "baseline_2022_oof": baseline_metrics,
            "baseline_mae_better_than_catboost_pct": float(mae_improvement_baseline),
            "baseline_rmse_better_than_catboost_pct": float(rmse_improvement_baseline),
            "sum_volume_2025_m3": total_2025,
            "sum_forecast_2028_m3_raw": total_2028,
            "sum_change_pct_raw": float((total_2028 / total_2025 - 1) * 100) if total_2025 else np.nan,
            "negative_predictions": int(forecast["Отрицательный прогноз"].sum()),
            "feature_count": int(len(model_features)),
            "tree_count": int(model.tree_count_),
            "model_depth": int(params.get("depth", 5)),
            "learning_rate": float(params.get("learning_rate", 0.04)),
            "l2_leaf_reg": float(params.get("l2_leaf_reg", 3)),
            "random_seed": int(params.get("random_seed", 42)),
            "diameter_feature_importance_pct": float(importance.loc[importance["Признак"].eq("diameter_mm"), "Важность, %"].iloc[0]) if importance["Признак"].eq("diameter_mm").any() else 0.0,
            "reference_predictions_match": reference_match,
            "reference_max_abs_diff_m3": max_ref_diff,
        }

        self.output_dir.mkdir(parents=True, exist_ok=True)
        forecast.to_csv(self.output_dir / "predictions_2028_catboost.csv",
                        index=False, encoding="utf-8-sig", sep=";", decimal=",")
        history.to_csv(self.output_dir / "historical_2022_2025.csv",
                       index=False, encoding="utf-8-sig", sep=";", decimal=",")
        importance.to_csv(self.output_dir / "feature_importance.csv",
                          index=False, encoding="utf-8-sig", sep=";", decimal=",")
        fold_metrics.to_csv(self.output_dir / "fold_metrics.csv",
                            index=False, encoding="utf-8-sig", sep=";", decimal=",")
        pd.DataFrame([
            {"Модель": "CatBoost OOF", **catboost_metrics},
            {"Модель": "Базовый прогноз: 2022 = 2025", **baseline_metrics},
        ]).to_csv(self.output_dir / "validation_metrics.csv",
                  index=False, encoding="utf-8-sig", sep=";", decimal=",")
        with (self.output_dir / "metrics.json").open("w", encoding="utf-8") as file:
            json.dump(metrics, file, ensure_ascii=False, indent=2)

        return CatBoostResult(
            forecast=forecast,
            history=history,
            validation=validation,
            feature_importance=importance,
            metrics=metrics,
            fold_metrics=fold_metrics,
            model_features=model_features,
            model_params=params,
        )
