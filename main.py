from PySide6.QtWidgets import QApplication
import sys

# اجعل التهيئة تسبق إنشاء الواجهة دائماً
from utils import init_all_db, DB_FILE
init_all_db()

def main():
    app = QApplication(sys.argv)

    # استيراد بعد التهيئة
    from ui.main_window import MainWindow

    w = MainWindow()
    w.show()
    sys.exit(app.exec())

if __name__ == "__main__":
    main()
