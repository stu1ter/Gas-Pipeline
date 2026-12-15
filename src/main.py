import ctypes
import sys
from pathlib import Path

import matplotlib

matplotlib.use("QtAgg")

from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import QApplication, QMessageBox

from dashboard import DashboardWindow
from data import DataLoader


def main() -> int:
    if hasattr(ctypes, "windll"):
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("gas.pipeline.app.1.0")

    app = QApplication(sys.argv)
    icon_path = Path(__file__).resolve().parent.parent / "assets" / "icon.png"
    if icon_path.exists():
        app.setWindowIcon(QIcon(str(icon_path)))

    # csv_path = Path(__file__).parent.parent / "data" / "ВсеДанныеАномалий.csv"
    csv_path = Path(__file__).resolve().parent.parent / "data" / "anomaly_data.csv"

    # Загрузка данных
    try:
        full_data = DataLoader().load_and_clean(str(csv_path))
    except Exception as e: # noqa: BLE001
        QMessageBox.critical(None, "Ошибка загрузки данных", str(e))
        return 1

    window = DashboardWindow(full_data)
    window.show()
    return app.exec()

if __name__ == "__main__":
    sys.exit(main())
