import sqlite3

conn = sqlite3.connect("shop.db")
sql = "SELECT id, name, price, stock FROM products"
for row in conn.execute(sql):
    print(row)
