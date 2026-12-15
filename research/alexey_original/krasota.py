import pandas as pd
import matplotlib.pyplot as plt
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SCRIPT_DIR.parent

pred = pd.read_csv(PROJECT_ROOT / "outputs" / "predictions_2028.csv")
full = pd.read_csv(PROJECT_ROOT / "outputs" / "pipe_corrosion_volumes_growth_v3.csv")

df = pred.merge(full[["pipe_id", "volume_2025"]], on="pipe_id", how="left")
df = df.sort_values("distance_m")

window = 25
df["vol_2025_smooth"] = df["volume_2025"].rolling(window, center=True, min_periods=1).mean()
df["pred_2028_smooth"] = df["volume_2028_pred"].rolling(window, center=True, min_periods=1).mean()

fig, axes = plt.subplots(2, 1, figsize=(14, 7), sharex=True)

# Верхний — log
axes[0].fill_between(df["distance_m"], df["volume_2025"], alpha=0.3, color="steelblue", label="Объём 2025")
axes[0].fill_between(df["distance_m"], df["volume_2028_pred"], alpha=0.3, color="darkorange", label="Прогноз 2028")
axes[0].set_yscale("log")
axes[0].set_ylabel("Объём (м³), log")
axes[0].set_title("Объём 2025 vs Прогноз на 2028")
axes[0].legend()
axes[0].grid(True, alpha=0.3)

# Нижний — сглаженный
axes[1].plot(df["distance_m"], df["vol_2025_smooth"], color="steelblue", linewidth=1.5, label="2025 (сглаженный)")
axes[1].plot(df["distance_m"], df["pred_2028_smooth"], color="darkorange", linewidth=1.5, label="2028 прогноз (сглаженный)")
axes[1].set_xlabel("Расстояние вдоль трассы (м)")
axes[1].set_ylabel("Объём (м³)")
axes[1].legend()
axes[1].grid(True, alpha=0.3)

plt.tight_layout()
plt.savefig(PROJECT_ROOT / "outputs" / "compare_2025_vs_2028.png", dpi=150)
print("График сохранён: outputs/compare_2025_vs_2028.png")