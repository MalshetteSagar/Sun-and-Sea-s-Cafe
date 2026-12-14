import sqlite3

def fix_db():
    conn = sqlite3.connect("database.db")
    cursor = conn.cursor()
    
    print("Checking 'orders' table...")
    cursor.execute("PRAGMA table_info(orders)")
    cols = [c[1] for c in cursor.fetchall()]
    
    if "created_at" not in cols:
        print("Adding 'created_at' column to 'orders' table...")
        try:
            cursor.execute("ALTER TABLE orders ADD COLUMN created_at DATETIME DEFAULT CURRENT_TIMESTAMP")
            print("Successfully added 'created_at' to 'orders'.")
        except Exception as e:
            print(f"Error adding 'created_at': {e}")
            print("Trying fallback without DEFAULT...")
            try:
                cursor.execute("ALTER TABLE orders ADD COLUMN created_at DATETIME")
                print("Successfully added 'created_at' (no default) to 'orders'.")
            except Exception as e2:
                print(f"Fallback failed: {e2}")

    if "table_number" not in cols:
        print("Adding 'table_number' column to 'orders' table...")
        try:
            cursor.execute("ALTER TABLE orders ADD COLUMN table_number TEXT")
            print("Successfully added 'table_number' to 'orders'.")
        except Exception as e:
            print(f"Error adding 'table_number': {e}")

    conn.commit()
    conn.close()
    print("Database check complete.")

if __name__ == "__main__":
    fix_db()
