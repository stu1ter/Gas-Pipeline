"""Проверяет модель, состав признаков, OOF-результаты и прогноз Алексея."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from models.catboost_volume import CatBoostVolumePredictor  # noqa: E402

result = CatBoostVolumePredictor(ROOT).run()
m = result.metrics
assert m["pipe_count"] == 2048
assert m["tree_count"] == 1000
assert len(result.model_features) == 11
assert m["negative_predictions"] == 26
assert m["reference_predictions_match"] is True
assert result.metrics["catboost_oof"]["n"] == 2048
print("Проверки пройдены.")
print("Признаки модели:", ", ".join(result.model_features))
print("Важность diameter_mm:", f"{m['diameter_feature_importance_pct']:.3f}%")
print("CatBoost OOF:", result.metrics["catboost_oof"])
print("Базовый прогноз:", result.metrics["baseline_2022_oof"])
print("Прогноз 2028 совпадает с файлом Алексея:", result.metrics["reference_predictions_match"])
