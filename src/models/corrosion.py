import pandas as pd


class CorrosionSpeedModel:
    ASPECT = 8

    def __init__(self):
        self.name = "Модель Виктории"

    def predict(self, df: pd.DataFrame, region: str, target_year: int) -> pd.DataFrame:
        col_map = self._resolve_columns(df)
        if col_map is None:
            raise ValueError(
                "Модель требует колонки: Регион, Год обследования, Номер трубы, "
                "Характер аббр. (или Характер особенности), Глубина %, Толщина мм, "
                "Длина мм, Ширина мм"
            )

        reg_df = df[df[col_map["region"]] == region].copy()
        if reg_df.empty:
            return pd.DataFrame()

        for key in ["year", "depth", "thick", "length", "width"]:
            col = col_map[key]
            reg_df[col] = pd.to_numeric(
                reg_df[col].astype(str).str.replace(",", ".", regex=False),
                errors="coerce",
            )

        years = reg_df[col_map["year"]].dropna().unique()
        if len(years) == 0:
            return pd.DataFrame()
        latest_year = int(max(years))

        if target_year <= latest_year:
            return pd.DataFrame()

        latest_df = reg_df[reg_df[col_map["year"]] == latest_year].copy()

        prev_years = sorted([int(y) for y in years if y < latest_year])
        if not prev_years:
            return pd.DataFrame()
        prev_year = max(prev_years)
        prev_df = reg_df[reg_df[col_map["year"]] == prev_year].copy()

        abbr_col = col_map["abbr"]
        if abbr_col == "Характер особенности":
            latest_corr = latest_df[
                latest_df[abbr_col].astype(str).str.lower().str.contains("коррозия", na=False)
            ].copy()
            prev_corr = prev_df[
                prev_df[abbr_col].astype(str).str.lower().str.contains("коррозия", na=False)
            ].copy()
        else:
            latest_corr = latest_df[
                latest_df[abbr_col].astype(str).str.strip().str.upper() == "CORR"
            ].copy()
            prev_corr = prev_df[
                prev_df[abbr_col].astype(str).str.strip().str.upper() == "CORR"
            ].copy()

        if latest_corr.empty or prev_corr.empty:
            return pd.DataFrame()

        for d in (latest_corr, prev_corr):
            d["_depth_mm"] = d[col_map["thick"]] * d[col_map["depth"]] / 100.0
            d["_volume"] = d[col_map["length"]] * d[col_map["width"]] * d["_depth_mm"]

        latest_vol = latest_corr.groupby(col_map["pipe"])["_volume"].sum().rename("V_curr")
        prev_vol = prev_corr.groupby(col_map["pipe"])["_volume"].sum().rename("V_prev")
        speed = pd.concat([latest_vol, prev_vol], axis=1).fillna(0)

        speed["dT"] = latest_year - prev_year
        speed["V_speed"] = (speed["V_curr"] - speed["V_prev"]) / speed["dT"]
        speed["V_speed"] = speed["V_speed"].clip(lower=0)

        def depth_from_volume(v):
            return (v / self.ASPECT ** 2) ** (1 / 3)

        speed["D_prev"] = depth_from_volume(speed["V_prev"])
        speed["D_curr"] = depth_from_volume(speed["V_curr"])
        speed["D_speed"] = (speed["D_curr"] - speed["D_prev"]) / speed["dT"]
        speed["D_speed"] = speed["D_speed"].clip(lower=0)

        latest_df = latest_df.merge(
            speed[["D_speed"]],
            left_on=col_map["pipe"],
            right_index=True,
            how="left",
        )

        dt = target_year - latest_year
        latest_df["_pred_depth_pct"] = (
            latest_df[col_map["depth"]]
            + latest_df["D_speed"].fillna(0) * dt / latest_df[col_map["thick"]] * 100.0
        ).clip(0, 100)

        latest_df["Глубина (история), %"] = latest_df[col_map["depth"]]
        latest_df[col_map["depth"]] = latest_df["_pred_depth_pct"]
        latest_df[col_map["year"]] = target_year
        latest_df = latest_df.drop(
            columns=["_pred_depth_pct", "D_speed"], errors="ignore"
        )

        return latest_df

    def _resolve_columns(self, df: pd.DataFrame) -> dict | None:
        col_map = {}

        for key, candidates in {
            "region": ["Регион", "Регион_швы"],
            "year": ["Год обследования", "Год обследования_швы"],
            "pipe": ["Номер трубы", "Номер трубы_швы"],
            "depth": ["Глубина, %", "Глубина, %_аном"],
            "thick": ["Толщина, мм", "Толщина, мм_швы", "Толщина, мм_аном"],
            "length": ["Длина, мм", "Длина, мм_аном"],
            "width": ["Ширина, мм", "Ширина, мм_аном"],
        }.items():
            for c in candidates:
                if c in df.columns:
                    col_map[key] = c
                    break
            else:
                return None

        for c in ["Характер аббр.", "Характер аббр._аном"]:
            if c in df.columns:
                col_map["abbr"] = c
                break
        else:
            if "Характер особенности" in df.columns:
                col_map["abbr"] = "Характер особенности"
            else:
                return None

        return col_map
