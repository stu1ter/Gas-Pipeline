"""Пересчёт прогноза и экспорт всех графиков CatBoost без запуска GUI."""

from pathlib import Path
import sys

import matplotlib
matplotlib.use("Agg")

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from models.catboost_volume import CatBoostVolumePredictor  # noqa: E402
from ui.catboost_figures import build_all_figures  # noqa: E402


result = CatBoostVolumePredictor(ROOT).run()
figures = build_all_figures(result)
figure_dir = ROOT / "outputs" / "catboost" / "figures"
figure_dir.mkdir(parents=True, exist_ok=True)

for name, figure in figures.items():
    path = figure_dir / f"{name}.png"
    figure.savefig(path, dpi=170, facecolor=figure.get_facecolor(), bbox_inches="tight")
    print("Сохранён график:", path.relative_to(ROOT))

print("\nПроверка 2025 года (OOF):")
for model_name, key in [("CatBoost", "catboost_oof"), ("Базовый прогноз 2022 = 2025", "baseline_2022_oof")]:
    values = result.metrics[key]
    print(f"{model_name}: N={values['n']}, MAE={values['mae']:.8e} м³, "
          f"RMSE={values['rmse']:.8e} м³, R²={values['r2']:.4f}")

print("\nПрогноз 2028:")
print("Труб:", result.metrics["pipe_count"])
print("Сумма объёма 2025, м³:", f"{result.metrics['sum_volume_2025_m3']:.8e}")
print("Сумма прогноза 2028, м³:", f"{result.metrics['sum_forecast_2028_m3_raw']:.8e}")
print("Изменение суммы, %:", f"{result.metrics['sum_change_pct_raw']:+.2f}")
print("Отрицательных прогнозов:", result.metrics["negative_predictions"])
print("Совпадение с сохранённым прогнозом Алексея:", result.metrics["reference_predictions_match"])
