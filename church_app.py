import sys, os, traceback
from datetime import datetime
from PyQt6.QtWidgets import QApplication, QMessageBox
from PyQt6.QtCore import QSettings

from core.constants import DB_PATH, FONT_SIZE_DEFAULT, make_stylesheet
from core.database import DB
from ui.views import LoginDialog, MainWindow

ERROR_LOG = os.path.join(os.path.dirname(DB_PATH), "error.log")


def _excepthook(exc_type, exc, tb):
    # PyQt6 aborts the whole app on an exception raised inside a slot (button
    # click etc.) unless sys.excepthook is replaced -- which is why a single
    # failed save used to close the program and force a re-login. Log it and
    # keep running instead.
    text = "".join(traceback.format_exception(exc_type, exc, tb))
    try:
        with open(ERROR_LOG, "a", encoding="utf-8") as f:
            f.write(f"\n[{datetime.now():%Y-%m-%d %H:%M:%S}]\n{text}")
    except OSError:
        pass
    sys.__stderr__.write(text)
    if QApplication.instance():
        QMessageBox.critical(
            None, "오류",
            f"처리 중 오류가 발생했습니다. 프로그램은 계속 사용할 수 있습니다.\n\n{exc}\n\n"
            f"(자세한 내용은 {ERROR_LOG} 에 기록되었습니다)",
        )


if __name__ == "__main__":
    sys.excepthook = _excepthook
    app = QApplication(sys.argv)
    saved_size = int(QSettings("BostonKoreanCatholic", "ChurchRegistry").value(
        "ui/font_size", FONT_SIZE_DEFAULT))
    app.setStyleSheet(make_stylesheet(saved_size))

    db = DB(DB_PATH)

    # Login → main window loop: logging out closes the main window and brings
    # the login/signup page back up instead of quitting the app.
    while True:
        login = LoginDialog(db)
        if login.exec() != LoginDialog.DialogCode.Accepted:
            break

        win = MainWindow(db)
        win.show()
        app.exec()
        if not win.logged_out:
            break
    sys.exit(0)
