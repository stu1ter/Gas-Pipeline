import pandas as pd
from catboost import CatBoostRegressor
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SCRIPT_DIR.parent

MODEL_PATH = PROJECT_ROOT / "outputs" / "models" / "catboost_volume_2025.cbm"
DATA_PATH = PROJECT_ROOT / "outputs" / "pipe_corrosion_volumes_growth_v3.csv"
OUT_PATH = PROJECT_ROOT / "outputs" / "predictions_2028.csv"

# Загружаем модель
model = CatBoostRegressor()
model.load_model(str(MODEL_PATH))

# Загружаем данные
df = pd.read_csv(DATA_PATH)

# Берём только колонки 2025 + статические
cols_2025 = [
    "pipe_id", "distance_m", "wall_thickness_mm",
    "volume_2025", "n_anom_2025", "max_depth_2025", "mean_depth_2025",
    "total_area_2025", "mean_area_per_anom_2025", "std_depth_2025",
    "mean_volume_per_anom_2025"
]
df = df[cols_2025].copy()

# Теперь переименовываем
rename = {
    "volume_2025": "volume_2022",
    "n_anom_2025": "n_anom_2022",
    "max_depth_2025": "max_depth_2022",
    "mean_depth_2025": "mean_depth_2022",
    "total_area_2025": "total_area_2022",
    "mean_area_per_anom_2025": "mean_area_per_anom_2022",
    "std_depth_2025": "std_depth_2022",
    "mean_volume_per_anom_2025": "mean_volume_per_anom",
}
df = df.rename(columns=rename)

features = [
    "volume_2022", "n_anom_2022", "max_depth_2022", "mean_depth_2022",
    "std_depth_2022", "total_area_2022", "mean_area_per_anom_2022",
    "mean_volume_per_anom", "wall_thickness_mm", "distance_m"
]

df["volume_2028_pred"] = model.predict(df[features])

df[["pipe_id", "distance_m", "volume_2028_pred"]].to_csv(OUT_PATH, index=False)

print("Готово")
print(df[["pipe_id", "volume_2028_pred"]].head(10))