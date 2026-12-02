import os
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QLabel, QLineEdit, 
                               QPushButton, QMessageBox)
from PySide6.QtGui import QIcon
from src.app.database import Database

class LoginWindow(QDialog):
    def __init__(self, db):
        super().__init__()
        self.db = db
        self.setWindowTitle("Авторизация — Мир мотоциклов")
        self.resize(300, 200)
        
        app_dir = os.path.dirname(os.path.abspath(__file__))
        src_dir = os.path.dirname(app_dir)
        icon_path = os.path.join(src_dir, "resources", "icon.ico")
        if os.path.exists(icon_path):
            self.setWindowIcon(QIcon(icon_path))
        
        layout = QVBoxLayout()
        layout.addWidget(QLabel("Введите логин:"))
        
        self.login_input = QLineEdit()
        self.login_input.setPlaceholderText("admin или client01")
        layout.addWidget(self.login_input)
        
        self.login_button = QPushButton("Войти")
        self.login_button.clicked.connect(self.check_login)
        layout.addWidget(self.login_button)
        
        self.setLayout(layout)

    def check_login(self):
        raw_login = self.login_input.text()
        login = raw_login.strip()
        
        if not login:
            QMessageBox.critical(self, "Ошибка", "Введите логин (пробелы не считаются)")
            return
        if len(login) < 3:
            QMessageBox.critical(self, "Ошибка", "Логин должен содержать минимум 3 символа")
            return

        result = self.db.check_login(login)
        
        if result is None:
            QMessageBox.warning(self, "Ошибка", "Пользователь не найден")
            return
            
        user_id, role_id, last_name, first_name, middle_name = result
        
        parts = [last_name, first_name]
        if middle_name:
            parts.append(middle_name)
        full_name = " ".join(parts)
        
        QMessageBox.information(self, "Информация", f"Добро пожаловать, {full_name}!")
        
        from src.app.main import MainWindow
        self.main_window = MainWindow(self.db, user_id, role_id, full_name)
        self.main_window.show()
        self.accept()