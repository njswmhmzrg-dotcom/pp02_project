import psycopg

class Database:
    def __init__(self):
        self.connection = None
        self.cursor = None
        self.connect()

    def connect(self):
        try:
            self.connection = psycopg.connect(
                host="localhost", port=5432, dbname="mir_moto",
                user="postgres", password="123"
            )
            self.cursor = self.connection.cursor()
            return True
        except psycopg.Error:
            return False

    def close_all(self):
        if self.cursor: self.cursor.close()
        if self.connection: self.connection.close()

    def get_categories(self):
        try:
            self.cursor.execute("SELECT DISTINCT category FROM models ORDER BY category;")
            return [row[0] for row in self.cursor.fetchall()]
        except Exception:
            self.connection.rollback()
            return []

    def get_products(self, search="", category="Все категории", sort_dir="По возрастанию"):
        params = [f"%{search}%", f"%{search}%"]
        query = """
            SELECT m.model_id, m.name, m.category, m.manufacturer, 
                   m.composition, m.base_price, m.image_path, 
                   COALESCE(SUM(si.quantity), 0) AS total_qty,
                   0 AS orders_count
            FROM models m
            LEFT JOIN stock_items si ON m.model_id = si.model_id
            WHERE (m.name ILIKE %s OR m.composition ILIKE %s)
        """
        try:
            test_sql = """
                SELECT m.model_id, m.name, m.category, m.manufacturer, 
                       m.composition, m.base_price, m.image_path, 
                       COALESCE(SUM(si.quantity), 0) AS total_qty,
                       (SELECT COUNT(*) FROM order_items oi 
                        JOIN stock_items s ON oi.stock_item_id = s.stock_item_id 
                        JOIN orders o ON oi.order_id = o.order_id
                        WHERE s.model_id = m.model_id AND o.order_date >= CURRENT_DATE - INTERVAL '1 month')
                FROM models m
                LEFT JOIN stock_items si ON m.model_id = si.model_id
                WHERE (m.name ILIKE %s OR m.composition ILIKE %s)
            """
            test_params = list(params)
            if category != "Все категории":
                test_sql += " AND m.category = %s"
                test_params.append(category)
            test_sql += " GROUP BY m.model_id"
            if sort_dir == "По возрастанию":
                test_sql += " ORDER BY m.base_price ASC"
            else:
                test_sql += " ORDER BY m.base_price DESC"
            
            self.cursor.execute(test_sql, tuple(test_params))
            return self.cursor.fetchall()
        except psycopg.errors.UndefinedTable:
            self.connection.rollback()
            if category != "Все категории":
                query += " AND m.category = %s"
                params.append(category)
            query += " GROUP BY m.model_id"
            if sort_dir == "По возрастанию":
                query += " ORDER BY m.base_price ASC"
            else:
                query += " ORDER BY m.base_price DESC"
                
            self.cursor.execute(query, tuple(params))
            return self.cursor.fetchall()

    def check_login(self, login):
        self.cursor.execute(
            "SELECT user_id, role_id, last_name, first_name, middle_name FROM users WHERE login = %s", 
            (login,)
        )
        return self.cursor.fetchone()

    def update_image_path(self, model_id, new_path):
        self.cursor.execute(
            "UPDATE models SET image_path = %s WHERE model_id = %s", 
            (new_path, model_id)
        )
        if self.cursor.rowcount != 1:
            raise ValueError("Модель не найдена")
        self.connection.commit()

    def get_orders(self):
        try:
            self.cursor.execute("SELECT order_id, order_date FROM orders ORDER BY order_id DESC;")
            return self.cursor.fetchall()
        except Exception:
            self.connection.rollback()
            return []

    def delete_order(self, order_id):
        self.cursor.execute("DELETE FROM orders WHERE order_id = %s;", (order_id,))
        self.connection.commit()

    def create_order(self, user_id, items):
        try:
            self.cursor.execute("INSERT INTO orders (user_id, status_id) VALUES (%s, 1) RETURNING order_id;", (user_id,))
            order_id = self.cursor.fetchone()[0]
            
            for item in items:
                stock_item_id = item['stock_item_id']
                qty = item['quantity']
                price = item['price']
                
                self.cursor.execute(
                    "INSERT INTO order_items (order_id, stock_item_id, quantity, unit_price) VALUES (%s, %s, %s, %s);",
                    (order_id, stock_item_id, qty, price)
                )
                self.cursor.execute(
                    "UPDATE stock_items SET quantity = quantity - %s WHERE stock_item_id = %s;",
                    (qty, stock_item_id)
                )
            self.connection.commit()
            return True, order_id
        except Exception as e:
            self.connection.rollback()
            return False, str(e)