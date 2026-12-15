# ОСНОВНОЙ ВАРИАНТ
"""
Обучение CatBoost для прогноза объёма коррозии на уровне трубы.

Целевая переменная: volume_2025 (суммарный объём коррозии на трубе в 2025 году)
Признаки: всё, что известно на 2022 год + статические свойства трубы
Валидация: упорядоченный K-Fold (трубы разбиваются на блоки вдоль трассы)
"""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd
from catboost import CatBoostRegressor
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score


# === ПУТИ ===
SCRIPT_DIR = Path(__file__).resolve().parent          # папка scripts/
PROJECT_ROOT = SCRIPT_DIR.parent                      # корень проекта
DEFAULT_DATA = PROJECT_ROOT / "data" / "catboost" / "pipe_corrosion_volumes_growth_v3.csv"
DEFAULT_MODEL_DIR = PROJECT_ROOT / "data" / "catboost" / "models"


# === ПРИЗНАКИ ===
# В обучение попадают только признаки, известные на 2022 год.
# Колонки 2025 года и любые производные от целевой переменной не используем
# (иначе будет утечка данных).
FEATURE_COLS = [
    "volume_2022",              # суммарный объём коррозии в 2022
    "n_anom_2022",              # количество аномалий в 2022
    "max_depth_2022",           # максимальная глубина
    "mean_depth_2022",          # средняя глубина
    "total_area_2022",          # суммарная площадь аномалий
    "mean_area_per_anom_2022",  # средняя площадь одной аномалии
    "wall_thickness_mm",        # толщина стенки (статика)
    "diameter_mm",              # диаметр (на участке константа, но оставляем)
    "distance_m",               # позиция трубы вдоль трассы
    "std_depth_2022",           # разброс глубин (неоднородность)
    "mean_volume_per_anom"      # средний объём одной аномалии
]
TARGET_COL = "volume_2025"      # что предсказываем


def kfold_validate(
    X: pd.DataFrame,
    y: pd.Series,
    n_folds: int = 5,
    params: dict | None = None,
) -> tuple[pd.DataFrame, np.ndarray]:
    """
    Упорядоченный K-Fold.

    Трубы уже отсортированы по distance_m.
    Делим их на n_folds последовательных блоков.
    На каждом шаге:
      - один блок — тестовый,
      - остальные блоки — обучающие.
    Так каждая труба ровно один раз попадает в тест,
    а модель всегда учится на данных, распределённых вдоль трассы.
    """
    if params is None:
        params = {}

    n = len(X)
    fold_size = n // n_folds
    results = []
    preds = np.full(n, np.nan)  # сюда складываем предсказания по всем фолдам

    for fold in range(n_folds):
        # Границы тестового блока
        test_start = fold * fold_size
        # Последний фолд забирает остаток строк
        test_end = test_start + fold_size if fold < n_folds - 1 else n

        test_idx = list(range(test_start, test_end))
        # Обучающие индексы — всё, кроме тестового блока
        train_idx = [i for i in range(n) if i not in test_idx]

        # Делим данные
        X_train = X.iloc[train_idx]
        y_train = y.iloc[train_idx]
        X_test = X.iloc[test_idx]
        y_test = y.iloc[test_idx]

        # Обучаем модель на текущем фолде
        model = CatBoostRegressor(**params)
        model.fit(X_train, y_train, verbose=False)

        # Предсказываем на тестовом блоке
        pred = model.predict(X_test)

        # Сохраняем результаты по каждой трубе
        for i, p, yt in zip(test_idx, pred, y_test.values):
            preds[i] = p
            results.append({
                "test_idx": i,
                "fold": fold,
                "y_true": float(yt),
                "y_pred": float(p),
                "abs_error": abs(float(p) - float(yt)),
            })

    return pd.DataFrame(results), preds


def train_final_model(X: pd.DataFrame, y: pd.Series, params: dict) -> CatBoostRegressor:
    """Обучает финальную модель на всех данных (для сохранения и дальнейшего использования)."""
    model = CatBoostRegressor(**params)
    model.fit(X, y, verbose=False)
    return model


def main():
    # === АРГУМЕНТЫ КОМАНДНОЙ СТРОКИ ===
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", type=Path, default=DEFAULT_DATA)
    parser.add_argument("--n-folds", type=int, default=5, help="Число фолдов")
    parser.add_argument("--iterations", type=int, default=1000)
    parser.add_argument("--learning-rate", type=float, default=0.04)
    parser.add_argument("--depth", type=int, default=5)
    parser.add_argument("--l2-leaf-reg", type=float, default=3.0)
    parser.add_argument("--save-model", action="store_true", help="Сохранить финальную модель")
    args = parser.parse_args()

    # === ЗАГРУЗКА ДАННЫХ ===
    # Сортировка по distance_m обязательна для упорядоченного K-Fold
    df = pd.read_csv(args.data)
    df = df.sort_values("distance_m").reset_index(drop=True)

    # В таблице v3 средний объём аномалии за 2022 год имеет суффикс _2022.
    # В сохранённой CatBoost-модели соответствующий признак называется mean_volume_per_anom.
    if "mean_volume_per_anom" not in df.columns and "mean_volume_per_anom_2022" in df.columns:
        df["mean_volume_per_anom"] = df["mean_volume_per_anom_2022"]

    # Проверяем, что все нужные колонки присутствуют
    missing = [c for c in FEATURE_COLS + [TARGET_COL] if c not in df.columns]
    if missing:
        raise ValueError(f"Missing columns: {missing}")

    X = df[FEATURE_COLS]
    y = df[TARGET_COL]

    # === ПАРАМЕТРЫ МОДЕЛИ ===
    params = {
        "iterations": args.iterations,
        "learning_rate": args.learning_rate,
        "depth": args.depth,
        "l2_leaf_reg": args.l2_leaf_reg,
        "loss_function": "RMSE",
        "random_seed": 42,          # для воспроизводимости
        "verbose": False,
    }

    print(f"Pipes: {len(df):,}")
    print(f"Features: {FEATURE_COLS}")
    print(f"Target: {TARGET_COL}")
    print(f"Params: {params}")

    # === КРОСС-ВАЛИДАЦИЯ ===
    val_results, oof_preds = kfold_validate(
        X, y,
        n_folds=args.n_folds,
        params=params,
    )

    # === МЕТРИКИ ===
    # Считаем по всем предсказаниям из всех фолдов
    mae = mean_absolute_error(val_results["y_true"], val_results["y_pred"])
    rmse = np.sqrt(mean_squared_error(val_results["y_true"], val_results["y_pred"]))
    r2 = r2_score(val_results["y_true"], val_results["y_pred"])

    print(f"\nOrdered 5-fold validation ({len(val_results)} test pipes):")
    print(f"MAE:  {mae:.2e} m³")
    print(f"RMSE: {rmse:.2e} m³")
    print(f"R²:   {r2:.3f}")

    # Сохраняем OOF-результат по каждой трубе.
    output_dir = PROJECT_ROOT / "outputs" / "catboost"
    output_dir.mkdir(parents=True, exist_ok=True)
    fold_by_index = np.full(len(df), -1, dtype=int)
    for row in val_results.itertuples(index=False):
        fold_by_index[int(row.test_idx)] = int(row.fold) + 1
    oof = df[["pipe_id", "distance_m", "volume_2022", "volume_2025"]].copy()
    oof["volume_2025_pred"] = oof_preds
    oof["abs_error"] = np.abs(oof["volume_2025_pred"] - oof["volume_2025"])
    oof["fold"] = fold_by_index
    oof.to_csv(output_dir / "retrained_oof_predictions.csv", index=False)

    metrics = {
        "n": int(len(df)), "mae": float(mae), "rmse": float(rmse), "r2": float(r2),
        "iterations": int(args.iterations), "depth": int(args.depth),
        "learning_rate": float(args.learning_rate), "l2_leaf_reg": float(args.l2_leaf_reg),
        "random_seed": 42, "folds": int(args.n_folds),
    }
    import json
    (output_dir / "retrained_oof_metrics.json").write_text(
        json.dumps(metrics, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"OOF predictions saved to {output_dir / 'retrained_oof_predictions.csv'}")

    # === СОХРАНЕНИЕ МОДЕЛИ (если указан флаг --save-model) ===
    if args.save_model:
        DEFAULT_MODEL_DIR.mkdir(parents=True, exist_ok=True)

        # Финальная модель обучается на всех данных
        model = train_final_model(X, y, params)
        model_path = DEFAULT_MODEL_DIR / "catboost_volume_2025.cbm"
        model.save_model(str(model_path))
        print(f"\nFinal model saved to {model_path}")

        # Важность признаков (по финальной модели)
        imp = pd.Series(model.get_feature_importance(), index=FEATURE_COLS).sort_values(ascending=False)
        print("\nFeature importance:")
        print(imp)


if __name__ == "__main__":
    main()