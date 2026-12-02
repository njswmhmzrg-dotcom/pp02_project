import sys
import os
import shutil
import uuid
import psycopg
from PySide6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, 
                               QHBoxLayout, QLabel, QScrollArea, QPushButton, 
                               QComboBox, QLineEdit, QStackedWidget, QDialog, 
                               QFileDialog, QMessageBox, QSpinBox, QTableWidget, QTableWidgetItem)
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtCore import Qt, QStandardPaths
from src.app.database import Database

APP_DIR = os.path.dirname(os.path.abspath(__file__))      
SRC_DIR = os.path.dirname(APP_DIR)                        
IMG_DIR = os.path.join(SRC_DIR, "resources", "Images")    

def calculate_price(product_id, base_price, cursor):
    cursor.execute("""
        SELECT COUNT(*) FROM order_items oi
        JOIN orders o ON oi.order_id = o.order_id
        WHERE oi.stock_item_id IN (
            SELECT stock_item_id FROM stock_items WHERE model_id = %s
        ) AND o.order_date >= CURRENT_DATE - INTERVAL '1 month'
    """, (product_id,))
    orders_count = cursor.fetchone()[0]
    if orders_count == 0:
        return round(float(base_price) * 0.75, 2)
    return base_price

def load_product_pixmap(image_path, fallback="picture.png"):
    if image_path:
        if os.path.isabs(image_path) and os.path.exists(image_path):
            pixmap = QPixmap(image_path)
        else:
            filename = os.path.basename(image_path)
            pixmap = QPixmap(os.path.join(IMG_DIR, filename))
        if not pixmap.isNull(): return pixmap
    fallback_path = os.path.join(IMG_DIR, fallback)
    pixmap = QPixmap(fallback_path)
    if pixmap.isNull():
        pixmap = QPixmap(160, 120)
        pixmap.fill(Qt.GlobalColor.lightGray)
    return pixmap

class CartWindow(QDialog):
    def __init__(self, main_window):
        super().__init__(main_window)
        self.main_win = main_window
        self.setWindowTitle("Корзина")
        self.resize(600, 400)
        
        layout = QVBoxLayout(self)
        self.table = QTableWidget()
        self.table.setColumnCount(4)
        self.table.setHorizontalHeaderLabels(["Название", "Кол-во", "Цена", "Сумма"])
        layout.addWidget(self.table)
        
        self.total_label = QLabel("Итого: 0.00 ₽")
        self.total_label.setStyleSheet("font-size: 18px; font-weight: bold;")
        layout.addWidget(self.total_label)
        
        btn_layout = QHBoxLayout()
        btn_checkout = QPushButton("Оформить заказ")
        btn_checkout.clicked.connect(self.checkout)
        btn_clear = QPushButton("Очистить")
        btn_clear.clicked.connect(self.clear_cart)
        btn_back = QPushButton("Назад")
        btn_back.clicked.connect(self.close)
        
        btn_layout.addWidget(btn_clear)
        btn_layout.addWidget(btn_checkout)
        btn_layout.addWidget(btn_back)
        layout.addLayout(btn_layout)
        
        self.update_table()

    def update_table(self):
        self.table.setRowCount(len(self.main_win.cart))
        total = 0
        for row, item in enumerate(self.main_win.cart):
            self.table.setItem(row, 0, QTableWidgetItem(item['name']))
            self.table.setItem(row, 1, QTableWidgetItem(str(item['quantity'])))
            self.table.setItem(row, 2, QTableWidgetItem(f"{item['price']} ₽"))
            item_total = item['quantity'] * item['price']
            self.table.setItem(row, 3, QTableWidgetItem(f"{item_total} ₽"))
            total += item_total
        self.total_label.setText(f"Итого: {total} ₽")

    def checkout(self):
        if not self.main_win.cart:
            QMessageBox.warning(self, "Ошибка", "Корзина пуста!")
            return
            
        success, result = self.main_win.db.create_order(self.main_win.user_id, self.main_win.cart)
        if success:
            QMessageBox.information(self, "Успех", f"Заказ №{result} успешно оформлен!")
            self.main_win.cart.clear()
            self.update_table()
            self.main_win.load_products()
            self.close()
        else:
            QMessageBox.critical(self, "Ошибка", f"Не удалось оформить заказ:\n{result}")

    def clear_cart(self):
        self.main_win.cart.clear()
        self.update_table()


class ProductCard(QDialog):
    def __init__(self, product_id, parent=None):
        super().__init__(parent)
        self.product_id = product_id
        self.db = parent.db
        self.setWindowTitle("Карточка товара")
        self.resize(400, 550)
        self.setup_ui()
        self.load_product()

    def setup_ui(self):
        layout = QVBoxLayout(self)
        self.image_label = QLabel()
        self.image_label.setAlignment(Qt.AlignCenter)
        
        self.load_img_btn = QPushButton("Загрузить изображение")
        self.load_img_btn.clicked.connect(self.load_image)
        
        self.name_label = QLabel()
        self.name_label.setStyleSheet("font-size: 18px; font-weight: bold;")
        self.price_label = QLabel()
        self.desc_label = QLabel()
        self.desc_label.setWordWrap(True)
        
        self.size_combo = QComboBox()
        self.size_combo.currentIndexChanged.connect(self.on_variant_changed)
        
        self.quantity_spin = QSpinBox()
        self.add_button = QPushButton("В корзину")
        self.add_button.clicked.connect(self.add_to_cart)

        layout.addWidget(self.image_label)
        layout.addWidget(self.load_img_btn)
        layout.addWidget(self.name_label)
        layout.addWidget(self.price_label)
        layout.addWidget(self.desc_label)
        layout.addWidget(QLabel("Выберите вариант:"))
        layout.addWidget(self.size_combo)
        layout.addWidget(QLabel("Количество:"))
        layout.addWidget(self.quantity_spin)
        layout.addWidget(self.add_button)

    def load_product(self):
        self.db.cursor.execute("""
            SELECT name, base_price, composition, image_path 
            FROM models WHERE model_id = %s
        """, (self.product_id,))
        product = self.db.cursor.fetchone()
        if not product: return
        
        name, price, desc, image_path = product
        final_price = calculate_price(self.product_id, price, self.db.cursor)
        
        self.name_label.setText(name)
        self.price_label.setText(f"{final_price} ₽")
        self.desc_label.setText(desc or "")
        self.image_label.setPixmap(load_product_pixmap(image_path).scaled(200, 200, Qt.KeepAspectRatio))

        self.db.cursor.execute("""
            SELECT stock_item_id, variant_id, quantity FROM stock_items 
            WHERE model_id = %s ORDER BY variant_id
        """, (self.product_id,))
        self.size_combo.clear()
        for stock_id, variant_id, qty in self.db.cursor.fetchall():
            self.size_combo.addItem(f"Вариант {variant_id}", (stock_id, qty))
        
        self.on_variant_changed()

    def on_variant_changed(self):
        data = self.size_combo.currentData()
        available = data[1] if data else 0
        self.quantity_spin.setRange(1 if available > 0 else 0, available)
        self.add_button.setEnabled(available > 0)

    def add_to_cart(self):
        data = self.size_combo.currentData()
        if not data: return
        stock_item_id, available = data
        qty = self.quantity_spin.value()
        if qty <= 0 or qty > available: return
        
        price_str = self.price_label.text().replace(' ₽', '')
        price = float(price_str)
        
        self.parent().add_to_cart(stock_item_id, self.name_label.text(), qty, price)
        QMessageBox.information(self, "Успех", "Товар добавлен в корзину")
        self.accept()

    def load_image(self):
        file_path, _ = QFileDialog.getOpenFileName(self, "Выберите изображение", "", "Images (*.png *.jpg *.jpeg)")
        if not file_path: return
        
        if QPixmap(file_path).isNull():
            QMessageBox.warning(self, "Ошибка", "Файл не является изображением")
            return

        base = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppLocalDataLocation)
        target_dir = os.path.join(base, "images")
        os.makedirs(target_dir, exist_ok=True)
        
        target_name = uuid.uuid4().hex + os.path.splitext(file_path)[1]
        target_path = os.path.join(target_dir, target_name)

        try:
            shutil.copy2(file_path, target_path)
            self.db.update_image_path(self.product_id, target_path)
            self.image_label.setPixmap(QPixmap(target_path).scaled(200, 200, Qt.KeepAspectRatio))
            QMessageBox.information(self, "Успех", "Изображение обновлено")
        except Exception as e:
            if os.path.exists(target_path): os.remove(target_path)
            QMessageBox.critical(self, "Ошибка", str(e))

class MainWindow(QMainWindow):
    def __init__(self, db, user_id, role_id, full_name):
        super().__init__()
        self.db = db
        self.user_id = user_id
        self.role_id = role_id
        self.full_name = full_name
        self.cart = []
        
        self.setWindowTitle("Мир мотоциклов")
        self.resize(1000, 700)
        
        self.stacked_widget = QStackedWidget()
        self.setCentralWidget(self.stacked_widget)
        
        self.catalog_page = QWidget()
        self.orders_page = QWidget()  
        
        self.setup_catalog_page()
        self.setup_orders_page()
        
        self.stacked_widget.addWidget(self.catalog_page)
        self.stacked_widget.addWidget(self.orders_page)
        
        self.switch_page(0)

    def setup_catalog_page(self):
        layout = QVBoxLayout(self.catalog_page)
        
        header = QHBoxLayout()
        header.addWidget(QLabel("Мир мотоциклов"))
        header.addStretch()
        header.addWidget(QLabel(f"ФИО: {self.full_name}"))
        
        btn_cart = QPushButton("Корзина")
        btn_cart.clicked.connect(self.open_cart)
        header.addWidget(btn_cart)
        
        btn_orders = QPushButton("Заказы")
        btn_orders.clicked.connect(lambda: self.switch_page(1))
        header.addWidget(btn_orders)
        
        btn_exit = QPushButton("Выйти")
        btn_exit.clicked.connect(self.close)
        header.addWidget(btn_exit)
        layout.addLayout(header)
        
        filters = QHBoxLayout()
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Поиск...")
        self.search_input.textChanged.connect(self.load_products)
        self.category_combo = QComboBox()
        self.category_combo.addItem("Все категории")
        self.category_combo.addItems(self.db.get_categories())
        self.category_combo.currentIndexChanged.connect(self.load_products)
        self.sort_combo = QComboBox()
        self.sort_combo.addItems(["По возрастанию", "По убыванию"])
        self.sort_combo.currentIndexChanged.connect(self.load_products)
        
        filters.addWidget(self.search_input)
        filters.addWidget(self.category_combo)
        filters.addWidget(self.sort_combo)
        layout.addLayout(filters)
        
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll_content = QWidget()
        self.scroll_layout = QVBoxLayout(self.scroll_content)
        self.scroll.setWidget(self.scroll_content)
        layout.addWidget(self.scroll)
        
        self.load_products()

    def setup_orders_page(self):
        layout = QVBoxLayout(self.orders_page)
        
        header = QHBoxLayout()
        btn_back = QPushButton("Назад в каталог")
        btn_back.clicked.connect(self.go_back)
        header.addWidget(btn_back)
        header.addStretch()
        layout.addLayout(header)
        
        layout.addWidget(QLabel("Список заказов:"))
        
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll_content = QWidget()
        self.orders_list_layout = QVBoxLayout(scroll_content)
        scroll.setWidget(scroll_content)
        
        layout.addWidget(scroll)
        self.load_orders()

    def load_orders(self):
        while self.orders_list_layout.count():
            child = self.orders_list_layout.takeAt(0)
            if child.widget():
                child.widget().deleteLater()

        orders = self.db.get_orders()
        if not orders:
            self.orders_list_layout.addWidget(QLabel("Заказов нет."))
            return
            
        for order in orders:
            o_id, o_date = order
            
            row_widget = QWidget()
            row_layout = QHBoxLayout(row_widget)
            row_layout.setContentsMargins(0, 5, 0, 5)
            
            date_str = str(o_date).split(' ')[0] 
            
            row_layout.addWidget(QLabel(f"Заказ №{o_id} от {date_str}"))
            row_layout.addStretch()
            
            btn_del = QPushButton("Удалить")
            btn_del.clicked.connect(lambda checked, oid=o_id: self.delete_order(oid))
            row_layout.addWidget(btn_del)
            
            self.orders_list_layout.addWidget(row_widget)
        
        self.orders_list_layout.addStretch()

    def delete_order(self, order_id):
        try:
            self.db.delete_order(order_id)
            QMessageBox.information(self, "Успех", "Заказ удалён")
            self.load_orders()
        except psycopg.errors.ForeignKeyViolation:
            self.db.connection.rollback()
            QMessageBox.critical(self, "Ошибка", "Заказ нельзя удалить: в нём есть позиции")
        except Exception as e:
            self.db.connection.rollback()
            QMessageBox.critical(self, "Ошибка", f"Ошибка: {e}")

    def add_to_cart(self, stock_item_id, name, quantity, price):
        for item in self.cart:
            if item['stock_item_id'] == stock_item_id:
                item['quantity'] += quantity
                return
        self.cart.append({
            'stock_item_id': stock_item_id,
            'name': name,
            'quantity': quantity,
            'price': price
        })

    def open_cart(self):
        cart_win = CartWindow(self)
        cart_win.exec()

    def load_products(self, *args):
        for i in reversed(range(self.scroll_layout.count())): 
            self.scroll_layout.itemAt(i).widget().setParent(None)
            
        products = self.db.get_products(
            self.search_input.text(), self.category_combo.currentText(), self.sort_combo.currentText()
        )
        
        for p in products:
            card = QWidget()
            card_layout = QHBoxLayout(card)
            
            img = QLabel()
            img.setPixmap(load_product_pixmap(p[6]).scaled(100, 100, Qt.KeepAspectRatio))
            card_layout.addWidget(img)
            
            info = QVBoxLayout()
            info.addWidget(QLabel(f"<b>{p[1]}</b>"))
            info.addWidget(QLabel(f"{p[2]} | {p[3]}"))
            info.addWidget(QLabel(f"В наличии: {p[7]} шт."))
            card_layout.addLayout(info)
            
            final_price = calculate_price(p[0], float(p[5]), self.db.cursor)
            price = QLabel(f"{final_price} ₽")
            price.setStyleSheet("font-size: 18px; font-weight: bold; color: #70B2AF;")
            card_layout.addWidget(price)
            
            btn = QPushButton("Открыть")
            btn.clicked.connect(lambda checked, pid=p[0]: ProductCard(pid, self).exec())
            card_layout.addWidget(btn)
            
            if p[7] <= 3:
                card.setStyleSheet("background-color: #FF8080; margin: 5px;")
                
            self.scroll_layout.addWidget(card)
        self.scroll_layout.addStretch()

    def go_back(self):
        current_index = self.stacked_widget.currentIndex()
        if current_index > 0:
            self.switch_page(current_index - 1)

    def switch_page(self, index):
        self.stacked_widget.setCurrentIndex(index)
        if index == 0:
            self.setWindowTitle("Мир мотоциклов — Каталог")
        elif index == 1:
            self.setWindowTitle("Мир мотоциклов — Заказы")

    def closeEvent(self, event):
        reply = QMessageBox.warning(self, "Выход", "Вы уверены?", 
                                    QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if reply == QMessageBox.Yes:
            event.accept()
        else:
            event.ignore()