import sqlite3

conn = sqlite3.connect('database.db')
cursor = conn.cursor()

try:
    cursor.execute("SELECT id, name, image_url FROM products WHERE name='Chai' OR id=503 LIMIT 5")
    rows = cursor.fetchall()
    for row in rows:
        print(f"ID: {row[0]}, Name: {row[1]}, Image URL: {repr(row[2])}")
except Exception as e:
    print("Error:", e)
finally:
    conn.close()
