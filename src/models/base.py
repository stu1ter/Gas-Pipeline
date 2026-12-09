from typing import Protocol

import pandas as pd


# Интерфейс для моделей прогнозирования
class PredictionModel(Protocol):
    name: str

    def predict(self, df: pd.DataFrame, region: str, target_year: int) -> pd.DataFrame:
        """
        Принимает полный исторический датафрейм, регион и целевой год.
        Возвращает датафрейм с предсказанными аномалиями.
        Если предсказание невозможно (мало данных), возвращает пустой pd.DataFrame.
        """
        ...
