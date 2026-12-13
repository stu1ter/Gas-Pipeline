from abc import ABC, abstractmethod

import numpy as np
import pandas as pd


# Базовый класс для моделей прогнозирования
class PredictionModel(ABC):
    name: str

    # Запускает прогноз модели и пересчитывает класс опасности
    def run(self, df: pd.DataFrame, region: str, target_year: int) -> pd.DataFrame:
        predicted_df = self.predict(df, region, target_year)
        if predicted_df.empty:
            return predicted_df
        return self._recalculate_hazard(predicted_df)

    # Выполняет прогноз геометрических параметров аномалий на целевой год
    @abstractmethod
    def predict(self, df: pd.DataFrame, region: str, target_year: int) -> pd.DataFrame:
        ...

    # Пересчитывает Pf, Psw, КБД и класс опасности по СТО Газпром 2-2.3-112-2007
    def _recalculate_hazard(self, df: pd.DataFrame) -> pd.DataFrame:
        required = {"Толщина, мм", "Диаметр, мм", "SMTS, МПа", "Длина, мм", "Глубина, %", "MAOP, МПа"}
        if not required.issubset(df.columns):
            return df

        res = df.copy()

        if "Характер аббр." in res.columns:
            is_corr = res["Характер аббр."].astype(str).str.strip().str.upper() == "CORR"
        elif "Характер особенности" in res.columns:
            is_corr = res["Характер особенности"].astype(str).str.lower().str.contains("коррозия", na=False)
        else:
            return res

        if not is_corr.any():
            return res

        def _num(col: str) -> pd.Series:
            s = res.loc[is_corr, col].astype(str).str.replace(",", ".", regex=False)
            return pd.Series(pd.to_numeric(s, errors="coerce"), index=s.index)

        t = _num("Толщина, мм")
        d_out = _num("Диаметр, мм")
        smts = _num("SMTS, МПа")
        length = _num("Длина, мм").fillna(0.0)
        depth_pct = _num("Глубина, %")
        maop = _num("MAOP, МПа")

        k_factor = pd.Series(1.8, index=t.index, dtype=float)
        if {"Pf, МПа", "Psw, МПа"}.issubset(res.columns):
            pf_old = _num("Pf, МПа")
            psw_old = _num("Psw, МПа")
            valid_k = (pf_old > 0) & (psw_old > 0)
            k_factor.loc[valid_k] = pf_old.loc[valid_k] / psw_old.loc[valid_k]

        d_mm = (depth_pct / 100.0) * t

        denom_q = (d_out * t).replace(0, np.nan)
        q_factor = np.sqrt(1.0 + 0.31 * (length ** 2) / denom_q)

        d_over_t = (d_mm / t).clip(lower=0.0, upper=1.0)
        numerator = 2.0 * t * smts * (1.0 - d_over_t)
        denominator = (d_out - t) * (1.0 - d_over_t / q_factor)

        pf_new = numerator / denominator.replace(0, np.nan)
        pf_new = pf_new.where(d_over_t < 1.0, 0.0).clip(lower=0.0)

        psw_new = pf_new / k_factor

        kbd_new = np.where(psw_new > 0, maop / psw_new, np.inf)
        kbd_series = pd.Series(kbd_new, index=t.index)

        for col_name in ("Pf, МПа", "Psw, МПа", "КБД"):
            if col_name in res.columns:
                res[col_name] = pd.to_numeric(
                    res[col_name].astype(str).str.replace(",", ".", regex=False),
                    errors="coerce",
                )

        res.loc[is_corr, "Pf, МПа"] = pf_new.round(2)
        res.loc[is_corr, "Psw, МПа"] = psw_new.round(2)
        if "КБД" in res.columns:
            res.loc[is_corr, "КБД"] = pd.Series(
                np.where(np.isfinite(kbd_series), kbd_series.round(2), 99.99),
                index=t.index,
            )

        valid_mask = kbd_series.notna()
        valid_idx = kbd_series.index[valid_mask]
        kbd_valid = kbd_series.loc[valid_idx]

        new_hazard = np.where(
            kbd_valid >= 1.15,
            "(a)",
            np.where(kbd_valid >= 1.0, "(b)", "(c)"),
        )
        if "Опасность" in res.columns:
            res.loc[valid_idx, "Опасность"] = new_hazard

        return res
