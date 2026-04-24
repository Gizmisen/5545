from pathlib import Path
from typing import Iterable

import pandas as pd


def _to_df(rows: Iterable[dict]) -> pd.DataFrame:
    data = list(rows)
    return pd.DataFrame(data) if data else pd.DataFrame()


def export_to_excel(applications: list[dict], products: list[dict], rejections: list[dict], output_file: str | Path) -> Path:
    output_path = Path(output_file)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    apps_df = _to_df(applications)
    products_df = _to_df(products)
    rejections_df = _to_df(rejections)

    with pd.ExcelWriter(output_path, engine="openpyxl") as writer:
        apps_df.to_excel(writer, sheet_name="Заявки", index=False)
        products_df.to_excel(writer, sheet_name="Товары", index=False)
        rejections_df.to_excel(writer, sheet_name="Отказы", index=False)

    return output_path
