from __future__ import annotations

from pathlib import Path
import sys

import matplotlib
matplotlib.use("Agg")

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from models.catboost_volume import CatBoostVolumePredictor  # noqa: E402
from ui.catboost_figures import build_all_figures  # noqa: E402


def main() -> int:
    result = CatBoostVolumePredictor(ROOT).run()
    figures = build_all_figures(result)
    output = ROOT / "outputs" / "catboost" / "figures"
    output.mkdir(parents=True, exist_ok=True)

    for name, figure in figures.items():
        path = output / f"{name}.png"
        figure.savefig(path, dpi=160, bbox_inches="tight")
        print(f"Сохранён график: {path}")

    print(f"Труб в прогнозе: {result.metrics['pipe_count']}")
    print(f"Отрицательных прогнозов: {result.metrics['negative_predictions']}")
    print(f"Изменение суммарного объёма: {result.metrics['sum_change_pct_raw']:+.2f}%")
    print("OOF CatBoost:", result.metrics["catboost_oof"])
    print("OOF базовый прогноз:", result.metrics["baseline_2022_oof"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
