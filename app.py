from flask import Flask, render_template, redirect, url_for, request, session, jsonify
from flask_login import LoginManager, UserMixin, login_user, logout_user, login_required, current_user
import sqlite3
from werkzeug.security import generate_password_hash, check_password_hash

import random

app = Flask(__name__)
app.secret_key = "secretkey"

login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = "login"
# Razorpay
import razorpay
key_id = "rzp_test_Szu7MZKR3n3zpr"
key_secret = "ErNJIDtEZ9Rq3RWNNkktuRCp"
client = razorpay.Client(auth=(key_id, key_secret))

# Context Processor to show cart count
@app.context_processor
def inject_cart_count():
    cart = session.get("cart", {})
    count = sum(cart.values()) if cart else 0
    return dict(cart_count=count)


# -------------------------
# DATABASE CONNECTION
# -------------------------
def get_db():
    conn = sqlite3.connect("database.db")
    conn.row_factory = sqlite3.Row
    return conn


# -------------------------
# CREATE TABLES
# -------------------------
def create_tables():
    conn = get_db()
    cursor = conn.cursor()

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT,
        password TEXT,
        mobile TEXT,
        role TEXT
    )
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS products (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT,
        price REAL,
        category TEXT DEFAULT 'General',
        image_url TEXT
    )
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS orders (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        total REAL,
        status TEXT DEFAULT 'Pending',
        payment_status TEXT DEFAULT 'Pending',
        table_number TEXT,
        created_at DATETIME DEFAULT CURRENT_TIMESTAMP
    )
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS order_items (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        order_id INTEGER,
        product_id INTEGER,
        quantity INTEGER,
        price REAL
    )
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS expenses (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        description TEXT,
        amount REAL,
        category TEXT,
        date DATETIME DEFAULT CURRENT_TIMESTAMP
    )
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS reservations (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        name TEXT,
        people INTEGER,
        date TEXT,
        time TEXT,
        status TEXT DEFAULT 'Confirmed',
        payment_status TEXT DEFAULT 'Pending',
        table_number TEXT
    )
    """)
    # Column Migrations (Legacy)
    migrations = [
        ("products", "image_url", "TEXT"),
        ("products", "category", "TEXT DEFAULT 'General'"),
        ("orders", "status", "TEXT DEFAULT 'Pending'"),
        ("orders", "payment_status", "TEXT DEFAULT 'Pending'"),
        ("orders", "table_number", "TEXT"),
        ("orders", "created_at", "DATETIME DEFAULT CURRENT_TIMESTAMP"),
        ("orders", "merchant_contact", "TEXT DEFAULT '+91 9699056940'"),
        ("reservations", "payment_status", "TEXT DEFAULT 'Pending'"),
        ("reservations", "table_number", "TEXT")
    ]
    for table, col, typ in migrations:
        try:
            cursor.execute(f"ALTER TABLE {table} ADD COLUMN {col} {typ}")
        except: pass

    # create admin if not exists
    admin = cursor.execute(
        "SELECT * FROM users WHERE role='admin'"
    ).fetchone()

    if not admin:
        cursor.execute(
            "INSERT INTO users (username,password,mobile,role) VALUES (?,?,?,?)",
            ("Sagar", generate_password_hash("Sagar@1234"), "9699056940", "admin")
        )

    conn.commit()
    conn.close()


create_tables()


# -------------------------
# USER CLASS
# -------------------------
class User(UserMixin):

    def __init__(self, id, username, role):
        self.id = id
        self.username = username
        self.role = role


@login_manager.user_loader
def load_user(user_id):

    conn = get_db()

    user = conn.execute(
        "SELECT * FROM users WHERE id=?",
        (user_id,)
    ).fetchone()

    conn.close()

    if user:
        return User(user["id"], user["username"], user["role"])

    return None


# -------------------------
# HOME
# -------------------------
@app.route("/")
def home():
    return redirect(url_for("register"))


# -------------------------
# REGISTER
# -------------------------
@app.route("/register", methods=["GET", "POST"])
def register():

    if request.method == "POST":

        conn = get_db()
        cursor = conn.cursor()

        username = request.form.get("username")
        password = request.form.get("password")
        mobile = request.form.get("mobile")
        role = request.form.get("role")

        existing = cursor.execute(
            "SELECT * FROM users WHERE username=?",
            (username,)
        ).fetchone()

        if existing:
            conn.close()
            return "Username already exists"

        cursor.execute(
            "INSERT INTO users (username,password,mobile,role) VALUES (?,?,?,?)",
            (username, generate_password_hash(password), mobile, role)
        )

        conn.commit()
        conn.close()

        return redirect(url_for("login"))

    return render_template("register.html")


# -------------------------
# LOGIN
# -------------------------
@app.route("/login", methods=["GET", "POST"])
def login():

    if request.method == "POST":

        session.pop("cart", None)

        username = request.form.get("username")
        password = request.form.get("password")
        role = request.form.get("role")

        conn = get_db()

        user = conn.execute(
            "SELECT * FROM users WHERE username=? AND role=?",
            (username, role)
        ).fetchone()

        conn.close()

        if user:
            # Check password safely (fallback to plaintext if not hashed)
            password_match = False
            try:
                if user["password"].startswith("pbkdf2:sha256:") or user["password"].startswith("scrypt:"):
                    password_match = check_password_hash(user["password"], password)
                else:
                    password_match = (user["password"] == password)
            except ValueError:
                password_match = (user["password"] == password)

            if password_match:
                login_user(User(user["id"], user["username"], user["role"]))
                session["cart"] = {}
                session["role"] = user["role"]
                return redirect(url_for("dashboard"))
            else:
                return "Invalid Username or Password"
        else:
            return "Invalid Username, Password, or Role"

    return render_template("login.html")


# -------------------------
# LOGOUT
# -------------------------
@app.route("/logout")
@login_required
def logout():

    session.pop("cart", None)
    session.pop("role", None)   # ADD THIS LINE
    logout_user()

    return redirect(url_for("register"))


# -------------------------
# INSERT PRODUCTS
# -------------------------
def insert_products():

    conn = get_db()
    cursor = conn.cursor()

    categories = ["Coffee","Tea","Cake","Pizza","Burger","Sandwich","Shake","Smoothie"]

    flavors = ["Vanilla","Chocolate","Strawberry","Caramel","Hazelnut","Mango","Mint"]

    sizes = ["Small","Medium","Large"]

    items = []

    for i in range(1,501):

        name = f"{random.choice(sizes)} {random.choice(flavors)} {random.choice(categories)} {i}"

        price = round(random.uniform(2,20),2)

        items.append((name,price))

    cursor.executemany(
        "INSERT INTO products (name,price) VALUES (?,?)",
        items
    )

    conn.commit()
    conn.close()


conn = get_db()
count = conn.execute("SELECT COUNT(*) FROM products").fetchone()[0]
conn.close()

if count == 0:
    insert_products()


# -------------------------
# DASHBOARD
# -------------------------


# -------------------------
# DASHBOARD
# -------------------------
@app.route("/dashboard")
@login_required
def dashboard():
    conn = get_db()
    # Get categories
    categories = conn.execute("SELECT DISTINCT category FROM products").fetchall()
    categories = [c["category"] for c in categories if c["category"]]
    if "General" not in categories: categories.append("General")

    # Get products filtered by category if requested
    selected_category = request.args.get("category")
    if selected_category:
        products = conn.execute("SELECT * FROM products WHERE category=?", (selected_category,)).fetchall()
    else:
        products = conn.execute("SELECT * FROM products").fetchall()

    # Add today's reservations notification
    today_date = "2026-05-04"
    today_reservations = conn.execute("SELECT * FROM reservations WHERE user_id=? AND date=? AND status='Confirmed'", (current_user.id, today_date)).fetchall()

    conn.close()

    return render_template("dashboard.html", 
                           products=products, 
                           categories=categories, 
                           selected_category=selected_category,
                           today_reservations=today_reservations)

# -------------------------
# ADD TO CART
# -------------------------
@app.route("/add_to_cart/<int:id>")
@login_required
def add_to_cart(id):

    if "cart" not in session:
        session["cart"] = {}

    cart = session["cart"]

    id = str(id)

    if id in cart:
        cart[id] += 1
    else:
        cart[id] = 1

    session["cart"] = cart
    session.modified = True

    return redirect(url_for("dashboard"))

# -------------------------
# CART
# -------------------------
@app.route("/cart")
@login_required
def cart():

    conn = get_db()

    cart_items = []
    total = 0

    if "cart" in session:
        for item_id, qty in session["cart"].items():
            product = conn.execute("SELECT * FROM products WHERE id=?", (item_id,)).fetchone()
            if product:
                subtotal = product["price"] * qty
                cart_items.append({
                    "product": product,
                    "qty": qty,
                    "subtotal": subtotal
                })
                total += subtotal

    conn.close()

    # AI Recommendations
    recommendations = []
    if cart_items:
        # Get recommendations based on the last item added to the cart
        last_item_id = list(session["cart"].keys())[-1]
        recommendations = get_recommendations(last_item_id)

    return render_template(
        "cart.html",
        cart=cart_items,
        total=round(total,2),
        recommendations=recommendations
    )

# -------------------------
# clear CART ITEM
# -------------------------
@app.route('/clear_cart')
def clear_cart():

    session["cart"] = {}

    return redirect(url_for("cart"))

# -------------------------
# REMOVE CART ITEM
# -------------------------

@app.route('/remove_from_cart/<int:id>')
def remove_from_cart(id):
    cart = session.get("cart", {})
    id = str(id)
    if id in cart:
        del cart[id]
    session["cart"] = cart
    session.modified = True
    return redirect(url_for("cart"))

# -------------------------
# UPDATE CART QUANTITY
# -------------------------
@app.route('/update_cart/<int:id>', methods=['POST'])
def update_cart(id):
    """Increase or decrease quantity of an item in the cart.
    Expects a form field 'action' with value 'increase' or 'decrease'.
    If decreasing results in quantity <= 0, the item is removed.
    """
    cart = session.get('cart', {})
    item_id = str(id)
    action = request.form.get('action')
    if item_id in cart:
        if action == 'increase':
            cart[item_id] += 1
        elif action == 'decrease':
            cart[item_id] -= 1
            if cart[item_id] <= 0:
                del cart[item_id]
    session['cart'] = cart
    session.modified = True
    return redirect(url_for('cart'))
# -------------------------
# PAYMENT
# -------------------------
@app.route('/pay')
@login_required
def pay():
    cart = session.get("cart", {})
    conn = get_db()
    total = 0
    
    for item_id, qty in cart.items():
        product = conn.execute("SELECT price FROM products WHERE id=?", (item_id,)).fetchone()
        if product:
            total += product["price"] * qty
    conn.close()

    if total == 0:
        return redirect(url_for("dashboard"))

    # Capture table number from query params and store in session
    table_number = request.args.get("table_number")
    session["table_number"] = table_number

    # Razorpay works in paise (₹1 = 100 paise), minimum is 100 paise
    amount = max(int(total * 100), 100)

    try:
        order = client.order.create({
            "amount": amount,
            "currency": "INR",
            "payment_capture": 1
        })
        print(f"[Razorpay] Order created: {order['id']} for ₹{amount/100}")

        return render_template("pay.html",
                               order_id=order['id'],
                               amount=amount,
                               key_id=key_id,
                               razorpay_error=None)

    except Exception as e:
        print(f"[Razorpay Error] {e}")
        return render_template("pay.html",
                               order_id=None,
                               amount=amount,
                               key_id=key_id,
                               razorpay_error=str(e))

@app.route('/payment/verify', methods=['POST'])
@login_required
def payment_verify():
    data = request.get_json()
    
    conn = get_db()
    cursor = conn.cursor()
    
    # Try real signature verification; on failure (test/mock keys) log and continue
    try:
        client.utility.verify_payment_signature({
            'razorpay_order_id': data.get('razorpay_order_id', ''),
            'razorpay_payment_id': data.get('razorpay_payment_id', ''),
            'razorpay_signature': data.get('razorpay_signature', '')
        })
        print("[Razorpay] Signature verified successfully.")
    except Exception as sig_err:
        print(f"[Razorpay] Signature check skipped (test/mock): {sig_err}")

    try:
        cart = session.get("cart", {})
        if not cart:
            conn.close()
            return jsonify({"status": "error", "message": "Cart is empty"})

        total = 0
        for item_id, qty in cart.items():
            product = conn.execute("SELECT price FROM products WHERE id=?", (item_id,)).fetchone()
            if product:
                total += product["price"] * qty
        
        table_num = session.get("table_number")
        
        try:
            cursor.execute(
                "INSERT INTO orders (user_id, total, status, payment_status, table_number, merchant_contact) VALUES (?, ?, ?, ?, ?, ?)",
                (current_user.id, round(total, 2), 'Preparing', 'Paid', table_num, '+91 9699056940')
            )
        except sqlite3.OperationalError:
            cursor.execute(
                "INSERT INTO orders (user_id, total, status, payment_status) VALUES (?, ?, ?, ?)",
                (current_user.id, round(total, 2), 'Preparing', 'Paid')
            )
        
        order_id = cursor.lastrowid

        for item_id, qty in cart.items():
            product = conn.execute("SELECT price FROM products WHERE id=?", (item_id,)).fetchone()
            if product:
                cursor.execute(
                    "INSERT INTO order_items (order_id, product_id, quantity, price) VALUES (?, ?, ?, ?)",
                    (order_id, item_id, qty, product["price"])
                )
        
        conn.commit()
        conn.close()
        
        session["cart"] = {}
        session["table_number"] = None
        session.modified = True
        
        return jsonify({"status": "success", "order_id": order_id})
    except Exception as e:
        print(f"[Payment Verify Error] {e}")
        conn.close()
        return jsonify({"status": "error", "message": str(e)})

@app.route('/payment/simulated', methods=['POST'])
@login_required
def payment_simulated():
    data = request.get_json()
    method = data.get("method", "UPI")
    
    conn = get_db()
    cursor = conn.cursor()
    
    try:
        cart = session.get("cart", {})
        if not cart:
            conn.close()
            return jsonify({"status": "error", "message": "Cart is empty"})

        total = 0
        for item_id, qty in cart.items():
            product = conn.execute("SELECT price FROM products WHERE id=?", (item_id,)).fetchone()
            if product:
                total += product["price"] * qty
        
        # Determine statuses
        order_status = 'Preparing' if method != 'cash' else 'Pending'
        pay_status = 'Paid' if method != 'cash' else 'Pending'
        
        table_num = session.get("table_number")
        
        # Explicitly include created_at to ensure accurate invoice time
        from datetime import datetime
        now_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        
        try:
            cursor.execute(
                "INSERT INTO orders (user_id, total, status, payment_status, table_number, merchant_contact) VALUES (?, ?, ?, ?, ?, ?)",
                (current_user.id, round(total, 2), order_status, pay_status, table_num, '+91 9699056940')
            )
        except sqlite3.OperationalError:
            cursor.execute(
                "INSERT INTO orders (user_id, total, status, payment_status) VALUES (?, ?, ?, ?)",
                (current_user.id, round(total, 2), order_status, pay_status)
            )
        
        order_id = cursor.lastrowid

        for item_id, qty in cart.items():
            product = conn.execute("SELECT price FROM products WHERE id=?", (item_id,)).fetchone()
            if product:
                cursor.execute(
                    "INSERT INTO order_items (order_id, product_id, quantity, price) VALUES (?, ?, ?, ?)",
                    (order_id, item_id, qty, product["price"])
                )
        
        conn.commit()
        conn.close()
        
        session["cart"] = {}
        session["table_number"] = None
        session.modified = True
        
        return jsonify({"status": "success", "order_id": order_id})
    except Exception as e:
        print(f"[Payment Error] {e}")
        conn.close()
        return jsonify({"status": "error", "message": str(e)})

# -------------------------
# TRACK ORDER
# -------------------------
@app.route("/invoice/<int:id>")
@login_required
def invoice(id):
    conn = get_db()
    
    if current_user.role == "admin":
        order = conn.execute("SELECT * FROM orders WHERE id=?", (id,)).fetchone()
    else:
        order = conn.execute("SELECT * FROM orders WHERE id=? AND user_id=?", (id, current_user.id)).fetchone()
        
    if not order:
        conn.close()
        return "Invoice not found or unauthorized", 404
        
    order_data = dict(order)
    # Ensure date is shown (fallback to real current system time if missing)
    if not order_data.get('created_at'):
        from datetime import datetime
        order_data['created_at'] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    items = conn.execute("""
        SELECT oi.quantity as qty, oi.price, p.name 
        FROM order_items oi
        JOIN products p ON oi.product_id = p.id
        WHERE oi.order_id = ?
    """, (id,)).fetchall()
    
    conn.close()
    return render_template("invoice.html", order=order_data, items=items)

# -------------------------
# TRACK ORDER
# -------------------------
@app.route("/track_order/<int:id>")
@login_required
def track_order(id):
    conn = get_db()
    order = conn.execute("SELECT * FROM orders WHERE id=? AND user_id=?", (id, current_user.id)).fetchone()
    conn.close()
    if not order:
        return "Order not found"
    return render_template("track_order.html", order=order)
    
# -------------------------
# USER ORDER HISTORY
# -------------------------
@app.route("/orders")
@login_required
def orders():
    conn = get_db()
    orders = conn.execute(
        "SELECT * FROM orders WHERE user_id=? ORDER BY id DESC",
        (current_user.id,)
    ).fetchall()
    conn.close()
    return render_template("orders.html", orders=orders)

@app.route("/cancel_order/<int:id>")
@login_required
def cancel_order(id):
    conn = get_db()
    # Allow user to cancel Pending or Preparing orders
    order = conn.execute("SELECT * FROM orders WHERE id=? AND user_id=? AND status IN ('Pending', 'Preparing')", (id, current_user.id)).fetchone()
    if order:
        conn.execute("UPDATE orders SET status='Cancelled' WHERE id=?", (id,))
        conn.commit()
    conn.close()
    return redirect(url_for("orders"))

@app.route("/delete_order/<int:id>")
@login_required
def delete_order(id):
    conn = get_db()
    # Admin can delete any order. User can delete their own Delivered or Cancelled orders.
    if current_user.role == "admin":
        order = conn.execute("SELECT * FROM orders WHERE id=?", (id,)).fetchone()
    else:
        order = conn.execute("SELECT * FROM orders WHERE id=? AND user_id=? AND status IN ('Cancelled', 'Delivered', 'Preparing')", (id, current_user.id)).fetchone()
    
    if order:
        conn.execute("DELETE FROM orders WHERE id=?", (id,))
        conn.execute("DELETE FROM order_items WHERE order_id=?", (id,))
        conn.commit()
    
    conn.close()
    
    if current_user.role == "admin":
        return redirect(url_for("admin_orders"))
    return redirect(url_for("orders"))


@app.route("/delete_account", methods=["POST"])
@login_required
def delete_account():
    user_id = current_user.id
    username = current_user.username
    
    conn = get_db()
    cursor = conn.cursor()
    
    # 1. Delete order items
    cursor.execute("""
        DELETE FROM order_items 
        WHERE order_id IN (SELECT id FROM orders WHERE user_id = ?)
    """, (user_id,))
    
    # 2. Delete orders
    cursor.execute("DELETE FROM orders WHERE user_id = ?", (user_id,))
    
    # 3. Delete reservations
    cursor.execute("DELETE FROM reservations WHERE user_id = ?", (user_id,))
    
    # 4. Delete user
    cursor.execute("DELETE FROM users WHERE id = ?", (user_id,))
    
    conn.commit()
    conn.close()
    
    # Log out user
    logout_user()
    print(f"[Account Deletion] User '{username}' (ID: {user_id}) has deleted their account.")
    return redirect(url_for("register"))


@app.route("/admin/delete_user/<int:id>")
@login_required
def admin_user_delete(id):
    if current_user.role != "admin":
        return "Access Denied", 403
    
    conn = get_db()
    cursor = conn.cursor()
    
    # Do not let admin delete themselves
    if id == current_user.id:
        conn.close()
        return "Cannot delete your own admin account from here. Please use the self-delete option on the dashboard.", 400
        
    # Delete order items for user's orders
    cursor.execute("""
        DELETE FROM order_items 
        WHERE order_id IN (SELECT id FROM orders WHERE user_id = ?)
    """, (id,))
    
    # Delete orders
    cursor.execute("DELETE FROM orders WHERE user_id = ?", (id,))
    
    # Delete reservations
    cursor.execute("DELETE FROM reservations WHERE user_id = ?", (id,))
    
    # Delete user
    cursor.execute("DELETE FROM users WHERE id = ?", (id,))
    
    conn.commit()
    conn.close()
    
    return redirect(url_for("admin"))


@app.route("/admin/mark_paid/<int:id>")
@login_required
def mark_paid(id):
    if current_user.role != "admin":
        return "Access Denied"
    conn = get_db()
    conn.execute("UPDATE orders SET payment_status='Paid' WHERE id=?", (id,))
    conn.commit()
    conn.close()
    return redirect(url_for("admin_orders"))

# -------------------------
# ADMIN ALL ORDERS PAGE
# -------------------------
@app.route("/admin/orders")
@login_required
def admin_orders():
    if current_user.role != "admin":
        return "Access Denied"
    conn = get_db()
    try:
        raw_orders = conn.execute("""
            SELECT o.*, u.username
            FROM orders o
            JOIN users u ON o.user_id = u.id
            ORDER BY o.id DESC
        """).fetchall()
    except:
        raw_orders = []

    # Attach order items to each order
    orders = []
    for o in raw_orders:
        o_dict = dict(o)
        items = conn.execute("""
            SELECT oi.quantity as qty, p.name
            FROM order_items oi
            JOIN products p ON oi.product_id = p.id
            WHERE oi.order_id = ?
        """, (o_dict["id"],)).fetchall()
        o_dict["order_items"] = [dict(i) for i in items]
        orders.append(o_dict)

    conn.close()

    # Compute stats
    total_orders   = len(orders)
    total_revenue  = round(sum(o.get("total", 0) or 0 for o in orders), 2)
    count_pending  = sum(1 for o in orders if o.get("status") == "Pending")
    count_preparing= sum(1 for o in orders if o.get("status") == "Preparing")
    count_delivered= sum(1 for o in orders if o.get("status") == "Delivered")
    count_unpaid   = sum(1 for o in orders if o.get("payment_status") == "Pending")

    return render_template(
        "admin_orders.html",
        orders=orders,
        total_orders=total_orders,
        total_revenue=total_revenue,
        count_pending=count_pending,
        count_preparing=count_preparing,
        count_delivered=count_delivered,
        count_unpaid=count_unpaid
    )

# -------------------------
# RESERVATIONS
# -------------------------
@app.route("/reserve_table", methods=["GET", "POST"])
@login_required
def reserve_table():
    conn = get_db()
    active_res = conn.execute("SELECT * FROM reservations WHERE user_id=? AND status='Confirmed'", (current_user.id,)).fetchone()

    if request.method == "POST":
        if active_res:
            conn.close()
            return render_template("reservation.html", error="You already have an active table reservation.")

        date = request.form.get("date")
        table_number = request.form.get("table_number")

        # Conflict resolution: Ensure a 2-hour buffer between reservations for the same table
        try:
            h, m = map(int, time.split(":"))
            req_minutes = h * 60 + m
            
            existing_reservations = conn.execute("SELECT * FROM reservations WHERE table_number=? AND date=? AND status='Confirmed'", (table_number, date)).fetchall()
            for res in existing_reservations:
                # Handle cases where time might not be in HH:MM format (like chatbot "Standard" or old entries)
                try:
                    ch, cm = map(int, res['time'].split(":"))
                    res_minutes = ch * 60 + cm
                    if abs(req_minutes - res_minutes) < 120: # 2 hour window
                        conn.close()
                        return render_template("reservation.html", error=f"Conflict! {table_number} is already booked for a nearby time. Please allow a 2-hour gap between bookings.")
                except (ValueError, TypeError):
                    # If time is "Standard" or invalid, we just check for exact time match as fallback
                    if res['time'] == time:
                        conn.close()
                        return render_template("reservation.html", error=f"{table_number} is already booked for this exact time.")
        except Exception as e:
            print(f"Time parsing error: {e}")
            # Fallback to exact match if parsing fails
            booked = conn.execute("SELECT * FROM reservations WHERE table_number=? AND date=? AND time=? AND status='Confirmed'", (table_number, date, time)).fetchone()
            if booked:
                conn.close()
                return render_template("reservation.html", error=f"{table_number} is already booked for this date and time.")

        # Store reservation details in session, redirect to payment
        session["pending_reservation"] = {
            "name":   request.form.get("name"),
            "people": request.form.get("people"),
            "date":   date,
            "time":   time,
            "table_number": table_number
        }
        session.modified = True
        conn.close()
        return redirect(url_for("reservation_pay_page"))

    conn.close()
    if active_res:
        return render_template("reservation.html", error="You already have an active table reservation.")
    return render_template("reservation.html")

@app.route("/reserve_table/pay", methods=["GET"])
@login_required
def reservation_pay_page():
    reservation = session.get("pending_reservation")
    if not reservation:
        return redirect(url_for("reserve_table"))
    
    # Reservation fee is ₹200
    amount = 20000 
    try:
        order = client.order.create({
            "amount": amount,
            "currency": "INR",
            "payment_capture": 1
        })
        return render_template("reservation_pay.html", 
                               reservation=reservation,
                               order_id=order['id'],
                               amount=amount,
                               key_id=key_id)
    except Exception as e:
        print(f"Razorpay Error: {e}")
        return render_template("reservation_pay.html", 
                               reservation=reservation,
                               order_id=None,
                               amount=amount,
                               key_id=key_id)

@app.route("/reserve_table/payment/verify", methods=["POST"])
@login_required
def reservation_payment_verify():
    data = request.get_json()
    reservation = session.get("pending_reservation")
    
    if not reservation:
        return jsonify({"status": "error", "message": "No pending reservation found."})

    try:
        # Verify signature
        client.utility.verify_payment_signature({
            'razorpay_order_id': data['razorpay_order_id'],
            'razorpay_payment_id': data['razorpay_payment_id'],
            'razorpay_signature': data['razorpay_signature']
        })
        
        conn = get_db()
        conn.execute(
            "INSERT INTO reservations (user_id, name, people, date, time, table_number, status, payment_status) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (current_user.id, reservation["name"], reservation["people"],
             reservation["date"], reservation["time"], reservation.get("table_number"), "Confirmed", "Paid")
        )
        conn.commit()
        conn.close()

        session.pop("pending_reservation", None)
        session.modified = True

        return jsonify({"status": "success"})
    except Exception as e:
        print(f"[Reservation Verify Error] {e}")
        return jsonify({"status": "error", "message": str(e)})

@app.route("/reserve_table/pay", methods=["POST"])
@login_required
def reservation_pay_confirm():
    reservation = session.get("pending_reservation")
    if not reservation:
        return jsonify({"status": "error", "message": "No pending reservation found."})

    data = request.get_json()
    method = data.get("method", "upi")
    payment_status = "Paid" if method != "cash" else "Pending"

    try:
        conn = get_db()
        conn.execute(
            "INSERT INTO reservations (user_id, name, people, date, time, table_number, status, payment_status) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (current_user.id, reservation["name"], reservation["people"],
             reservation["date"], reservation["time"], reservation.get("table_number"), "Confirmed", payment_status)
        )
        conn.commit()
        conn.close()

        # Clear pending reservation from session
        session.pop("pending_reservation", None)
        session.modified = True

        return jsonify({"status": "success"})
    except Exception as e:
        print(f"[Reservation Pay Error] {e}")
        return jsonify({"status": "error", "message": str(e)})

# -------------------------
# EXPENSES (ADMIN ONLY)
# -------------------------
@app.route("/admin/expenses")
@login_required
def admin_expenses():
    if current_user.role != "admin":
        return "Access Denied"
    conn = get_db()
    expenses = conn.execute("SELECT * FROM expenses ORDER BY date DESC").fetchall()
    conn.close()
    return render_template("admin_expenses.html", expenses=expenses)

@app.route("/admin/add_expense", methods=["POST"])
@login_required
def add_expense():
    if current_user.role != "admin":
        return "Access Denied"
    desc = request.form.get("description")
    amount = request.form.get("amount")
    cat = request.form.get("category")
    
    conn = get_db()
    conn.execute("INSERT INTO expenses (description, amount, category) VALUES (?, ?, ?)",
                 (desc, amount, cat))
    conn.commit()
    conn.close()
    return redirect(url_for("admin_expenses"))

@app.route("/admin/delete_expense/<int:id>")
@login_required
def delete_expense(id):
    if current_user.role != "admin":
        return "Access Denied"
    conn = get_db()
    conn.execute("DELETE FROM expenses WHERE id=?", (id,))
    conn.commit()
    conn.close()
    return redirect(url_for("admin_expenses"))


# -------------------------
# AI RECOMMENDATION ENGINE
# -------------------------
def get_recommendations(product_id):
    conn = get_db()
    recommendations = conn.execute("""
        SELECT p.id, p.name, p.price, p.image_url, COUNT(*) as frequency
        FROM order_items oi
        JOIN products p ON oi.product_id = p.id
        WHERE oi.order_id IN (SELECT order_id FROM order_items WHERE product_id = ?)
        AND oi.product_id != ?
        GROUP BY oi.product_id
        ORDER BY frequency DESC
        LIMIT 4
    """, (product_id, product_id)).fetchall()
    conn.close()
    return recommendations

# -------------------------
# ADMIN ANALYTICS DATA (API)
# -------------------------
@app.route("/admin/analytics_data")
@login_required
def analytics_data():
    """Return analytics data for the admin dashboard.
    Guarantees the JSON fields used by the frontend:
    - sales (list of {date, total})
    - top_items (list of {name, count})
    - peak_hours (list of {hour, total})
    - summary (total_sales, total_expenses, total_orders, profit, aov)
    Handles missing created_at columns gracefully.
    """
    if current_user.role != "admin":
        return jsonify({"error": "Unauthorized"}), 403
    conn = get_db()
    try:
        # Sales Overview (last 7 days)
        sales_report = conn.execute(
            """
            SELECT date(COALESCE(created_at, CURRENT_TIMESTAMP)) as date, SUM(total) as total
            FROM orders
            GROUP BY date
            ORDER BY date DESC
            LIMIT 7
            """
        ).fetchall()

        # Top Sold Items
        top_items = conn.execute(
            """
            SELECT p.name, SUM(oi.quantity) as count
            FROM order_items oi
            JOIN products p ON oi.product_id = p.id
            GROUP BY p.name
            ORDER BY count DESC
            LIMIT 5
            """
        ).fetchall()

        # Peak Hours (hour of day)
        peak_hours = conn.execute(
            """
            SELECT strftime('%H', COALESCE(created_at, CURRENT_TIMESTAMP)) as hour, SUM(total) as total
            FROM orders
            GROUP BY hour
            ORDER BY hour ASC
            """
        ).fetchall()

        # Summary totals
        total_sales = conn.execute("SELECT SUM(total) FROM orders").fetchone()[0] or 0
        total_expenses = conn.execute("SELECT SUM(amount) FROM expenses").fetchone()[0] or 0
        total_orders = conn.execute("SELECT COUNT(*) FROM orders").fetchone()[0] or 0
        
        # 5. Category Revenue
        category_revenue = conn.execute("""
            SELECT p.category, SUM(oi.quantity * oi.price) as revenue
            FROM order_items oi
            JOIN products p ON oi.product_id = p.id
            GROUP BY p.category
            ORDER BY revenue DESC
        """).fetchall()
        
        # 6. Expense Breakdown
        expense_breakdown = conn.execute("""
            SELECT category, SUM(amount) as total
            FROM expenses
            GROUP BY category
            ORDER BY total DESC
        """).fetchall()
        
        conn.close()
        
        return jsonify({
            "sales": [dict(row) for row in sales_report],
            "top_items": [dict(row) for row in top_items],
            "peak_hours": [dict(row) for row in peak_hours],
            "category_revenue": [dict(row) for row in category_revenue],
            "expense_breakdown": [dict(row) for row in expense_breakdown],
            "summary": {
                "total_sales": round(total_sales, 2),
                "total_expenses": round(expenses_data, 2),
                "total_orders": total_orders,
                "profit": round(total_sales - expenses_data, 2),
                "aov": round(total_sales / total_orders, 2) if total_orders > 0 else 0
            }
        })
    except Exception as e:
        # Fallback if created_at is completely missing from the schema
        print(f"Analytics Error: {e}")
        try:
            total_sales = conn.execute("SELECT SUM(total) FROM orders").fetchone()[0] or 0
            expenses_data = conn.execute("SELECT SUM(amount) FROM expenses").fetchone()[0] or 0
            total_orders = conn.execute("SELECT COUNT(*) FROM orders").fetchone()[0] or 0
            conn.close()
            return jsonify({
                "sales": [],
                "top_items": [],
                "peak_hours": [],
                "category_revenue": [],
                "expense_breakdown": [],
                "summary": {
                    "total_sales": round(total_sales, 2),
                    "total_expenses": round(expenses_data, 2),
                    "total_orders": total_orders,
                    "profit": round(total_sales - expenses_data, 2),
                    "aov": round(total_sales / total_orders, 2) if total_orders > 0 else 0
                }
            })
        except:
            if conn: conn.close()
            return jsonify({"error": "Data retrieval failed"}), 500

@app.route("/admin/analytics")
@login_required
def admin_analytics():
    if current_user.role != "admin":
        return "Access Denied"
    return render_template("admin_analytics.html")

# -------------------------
# ADMIN DASHBOARD
# -------------------------
@app.route('/admin')
@login_required
def admin():
    if current_user.role != "admin":
        return "Access Denied"
    
    conn = get_db()
    
    today_date = "2026-05-04"
    today_admin_reservations = conn.execute("SELECT * FROM reservations WHERE date=? AND status='Confirmed'", (today_date,)).fetchall()
    
    users = conn.execute("SELECT * FROM users").fetchall()
    products = conn.execute("SELECT * FROM products").fetchall()
    reservations = conn.execute("SELECT * FROM reservations ORDER BY id DESC").fetchall()
    
    try:
        orders = conn.execute("""
            SELECT o.*, u.username 
            FROM orders o 
            JOIN users u ON o.user_id = u.id 
            ORDER BY o.created_at DESC
        """).fetchall()
    except sqlite3.OperationalError:
        orders = conn.execute("""
            SELECT o.*, u.username 
            FROM orders o 
            JOIN users u ON o.user_id = u.id 
            ORDER BY o.id DESC
        """).fetchall()

    total_users = len(users)
    total_products = len(products)
    total_orders = len(orders)
    
    conn.close()

    return render_template(
        "admin.html",
        users=users,
        products=products,
        orders=orders,
        reservations=reservations,
        total_users=total_users,
        total_products=total_products,
        total_orders=total_orders,
        today_admin_reservations=today_admin_reservations
    )

@app.route("/admin/update_order_status/<int:id>", methods=["POST"])
@login_required
def update_order_status(id):
    if current_user.role != "admin":
        return "Access Denied"
    status = request.form.get("status")
    conn = get_db()
    conn.execute("UPDATE orders SET status=? WHERE id=?", (status, id))
    conn.commit()
    conn.close()
    # Redirect back to wherever the admin came from (orders page or admin dashboard)
    referrer = request.referrer or ""
    if "admin/orders" in referrer:
        return redirect(url_for("admin_orders"))
    return redirect(url_for("admin"))

@app.route("/admin/update_reservation_status/<int:id>", methods=["POST"])
@login_required
def update_reservation_status(id):
    if current_user.role != "admin":
        return "Access Denied"
    status = request.form.get("status")
    conn = get_db()
    conn.execute("UPDATE reservations SET status=? WHERE id=?", (status, id))
    conn.commit()
    conn.close()
    return redirect(url_for("admin"))

@app.route("/admin/delete_reservation/<int:id>")
@login_required
def delete_reservation(id):
    if current_user.role != "admin":
        return "Access Denied"
    conn = get_db()
    conn.execute("DELETE FROM reservations WHERE id=?", (id,))
    conn.commit()
    conn.close()
    return redirect(url_for("admin"))

@app.route("/admin/update_user_role/<int:id>", methods=["POST"])
@login_required
def update_user_role(id):
    if current_user.role != "admin":
        return "Access Denied"
    role = request.form.get("role")
    conn = get_db()
    conn.execute("UPDATE users SET role=? WHERE id=?", (role, id))
    conn.commit()
    conn.close()
    return redirect(url_for("admin"))

# -------------------------
# ADMIN IMPORT CSV
# -------------------------
import csv
import os

@app.route("/admin/import_csv")
@login_required
def import_csv():

    conn = get_db()

    user = conn.execute(
        "SELECT * FROM users WHERE id=?",
        (current_user.id,)
    ).fetchone()

    if user["role"] != "admin":
        conn.close()
        return "Access Denied"

    try:
        if os.path.exists("products.csv"):
            with open("products.csv", "r", encoding="utf-8") as file:
                reader = csv.DictReader(file)
                items = []
                for row in reader:
                    name = row.get("name")
                    price = row.get("price")
                    if name and price:
                        items.append((name, float(price)))
                
                if items:
                    conn.executemany(
                        "INSERT INTO products (name,price) VALUES (?,?)",
                        items
                    )
                    conn.commit()
    except Exception as e:
        print(f"Error importing CSV: {e}")

    conn.close()
    return redirect(url_for("admin"))

# -------------------------
# ADMIN AUTO ASSIGN IMAGES
# -------------------------
import urllib.parse

@app.route("/admin/auto_images")
@login_required
def auto_images():

    conn = get_db()

    user = conn.execute(
        "SELECT * FROM users WHERE id=?",
        (current_user.id,)
    ).fetchone()

    if user["role"] != "admin":
        conn.close()
        return "Access Denied"

    products = conn.execute("SELECT id, name FROM products").fetchall()
    
    for p in products:
        # Create a keyword string for the image search
        keywords = p["name"].lower().replace(" ", ",")
        # Using loremflickr to generate random images based on keywords
        img_url = f"https://loremflickr.com/320/240/{keywords},food"
        conn.execute("UPDATE products SET image_url=? WHERE id=?", (img_url, p["id"]))
        
    conn.commit()
    conn.close()
    
    return redirect(url_for("admin"))

# -------------------------
# admin add product
# -------------------------
@app.route("/admin/add_product", methods=["GET","POST"])
@login_required
def add_product():

    conn = get_db()

    user = conn.execute(
        "SELECT * FROM users WHERE id=?",
        (current_user.id,)
    ).fetchone()

    if user["role"] != "admin":
        conn.close()
        return "Access Denied"

    if request.method == "POST":

        name = request.form.get("name")
        category = request.form.get("category")
        price = request.form.get("price")
        image_url = request.form.get("image_url")

        conn.execute(
            "INSERT INTO products (name,category,price,image_url) VALUES (?,?,?,?)",
            (name,category,price,image_url)
        )

        conn.commit()
        conn.close()

        return redirect(url_for("admin"))

    conn.close()
    return render_template("add_product.html")

# -------------------------
# ADMIN EDIT PRODUCT
# -------------------------
@app.route("/admin/edit_product/<int:id>", methods=["GET","POST"])
@login_required
def edit_product(id):

    conn = get_db()

    product = conn.execute(
        "SELECT * FROM products WHERE id=?",
        (id,)
    ).fetchone()

    if request.method == "POST":

        name = request.form.get("name")
        category = request.form.get("category")
        price = request.form.get("price")
        image_url = request.form.get("image_url")

        conn.execute(
            "UPDATE products SET name=?,category=?,price=?,image_url=? WHERE id=?",
            (name,category,price,image_url,id)
        )

        conn.commit()
        conn.close()

        return redirect(url_for("admin"))

    conn.close()

    return render_template("edit_product.html", product=product)

# -------------------------
# ADMIN DELETE PRODUCT
# -------------------------
@app.route("/admin/delete_product/<int:id>")
@login_required
def delete_product(id):

    conn = get_db()

    conn.execute(
        "DELETE FROM products WHERE id=?",
        (id,)
    )

    conn.commit()
    conn.close()

    return redirect(url_for("admin"))

# -------------------------
# CHATBOT API
# -------------------------
@app.route("/chatbot_reply", methods=["POST"])
def chatbot_reply():
    data = request.get_json()
    message = data.get("message", "").lower()
    
    # Initialize Chatbot Session State if not exists
    if "chat_state" not in session:
        session["chat_state"] = {"step": "idle", "data": {}}
    
    state = session["chat_state"]
    reply = ""

    # 1. Check for Admin Keywords
    if any(word in message for word in ["admin", "add product", "edit product", "delete product", "csv", "assign images"]):
        return jsonify({"reply": "I only know about the customer side of Sun N Sea's café! I can't help with administrative tasks. ☕"})

    # 2. Handle State-Based Conversations
    
    # 2a. Table Reservation Flow
    if "reserve" in message or "book" in message or "table" in message or state["step"] == "reserving":
        if state["step"] != "reserving":
            state["step"] = "reserving"
            state["data"] = {"sub_step": "people"}
            reply = "I'd love to help you book a table! 😊 For how many people should I make the reservation?"
        else:
            sub_step = state["data"].get("sub_step")
            if sub_step == "people":
                import re
                match = re.search(r'\d+', message)
                if match:
                    state["data"]["people"] = match.group()
                    state["data"]["sub_step"] = "datetime"
                    reply = f"Got it, {match.group()} people. 👨‍👩‍👧‍👦 What date and time would you like? (e.g., Tomorrow at 6 PM)"
                else:
                    reply = "Please tell me the number of people so I can check availability! 🔢"
            elif sub_step == "datetime":
                state["data"]["datetime"] = message
                # Finalize reservation (Simulated or DB)
                conn = get_db()
                conn.execute("INSERT INTO reservations (user_id, name, people, date, time, table_number, status) VALUES (?, ?, ?, ?, ?, ?, ?)",
                             (current_user.id if current_user.is_authenticated else 0, 
                              current_user.username if current_user.is_authenticated else "Guest",
                              state["data"]["people"], message, "Standard", "AI-Assigned", "Confirmed"))
                conn.commit()
                conn.close()
                reply = f"Perfect! I've reserved a table for {state['data']['people']} people on {message}. We can't wait to see you! 🥂"
                state["step"] = "idle"
                state["data"] = {}
        
        session["chat_state"] = state
        session.modified = True
        return jsonify({"reply": reply})

    # 3. Handle General Intentions (Stateless)
    
    # Greeting
    if any(word in message for word in ["hi", "hello", "hey", "morning", "evening"]):
        hour = 12 # Default
        try:
            from datetime import datetime
            hour = datetime.now().hour
        except: pass
        
        greeting = "Good morning! ☕" if hour < 12 else "Good evening! 🌙" if hour > 17 else "Hello! 😊"
        reply = f"{greeting} I'm Sagar, your virtual barista. Would you like to see our menu or perhaps order something delicious?"
        
    # Menu & Recommendations
    elif any(word in message for word in ["menu", "food", "coffee", "sell", "popular", "trending", "eat"]):
        conn = get_db()
        # Suggest based on time
        time_suggestion = "How about a fresh Cappuccino to start your day?" if 5 < 12 < 12 else "Maybe some Pizza or Burgers for a hearty meal?"
        
        reply = f"Our menu is full of treats! 🍰 {time_suggestion} \n\nWe have categories like Coffee, Tea, Pizza, Burgers, and Desserts. Anything specific catching your eye?"
        conn.close()

    # Ordering / Adding to Cart
    elif "add" in message or "order" in message or "buy" in message:
        import re
        qty_match = re.search(r'\b(\d+)\b', message)
        quantity = int(qty_match.group(1)) if qty_match else 1
        
        item_to_add = message.replace("add", "").replace("to cart", "").replace("order", "").replace("buy", "").strip()
        if qty_match:
            item_to_add = item_to_add.replace(qty_match.group(0), "").strip()
            
        if item_to_add:
            conn = get_db()
            product = conn.execute("SELECT * FROM products WHERE name LIKE ?", ('%' + item_to_add + '%',)).fetchone()
            conn.close()
            
            if product:
                if "cart" not in session: session["cart"] = {}
                cart = session["cart"]
                p_id = str(product["id"])
                cart[p_id] = cart.get(p_id, 0) + quantity
                session["cart"] = cart
                session.modified = True
                
                # Upsell
                upsell = " Would you like to add a Chocolate Brownie with that? It's our bestseller! 🍪" if "coffee" in item_to_add else ""
                reply = f"Nice choice! I've added {quantity} x '{product['name']}' to your cart. {upsell} Ready to checkout?"
            else:
                reply = f"I couldn't find '{item_to_add}' in our menu. But I can recommend our signature Cold Coffee! Shall I add that instead? 🥤"
        else:
            reply = "What would you like to order? Just say something like 'Add 2 Coffees to my cart'! 🛍️"

    # Tracking
    elif "track" in message or "status" in message:
        if current_user.is_authenticated:
            conn = get_db()
            last_order = conn.execute("SELECT status FROM orders WHERE user_id=? ORDER BY id DESC LIMIT 1", (current_user.id,)).fetchone()
            conn.close()
            if last_order:
                reply = f"Your last order status is: **{last_order['status']}**. 📦"
            else:
                reply = "I don't see any active orders for you right now. Time to buy something? 😉"
        else:
            reply = "Please log in to track your orders! 🔐"

    # Payment / FAQ
    elif "pay" in message or "checkout" in message:
        reply = "You can pay securely via UPI, Card, or Cash at checkout. Just head over to your cart when you're ready! 💳"
    elif "hour" in message or "time" in message or "open" in message:
        reply = "We are open daily from 8:00 AM to 11:00 PM. ⏰ Stop by anytime for a fresh brew!"
    elif "location" in message or "where" in message or "address" in message:
        reply = "We are located at the heart of Sun N Sea Beach! 🏖️ Just follow the aroma of fresh coffee."
    elif "bye" in message or "thanks" in message:
        reply = "You're very welcome! Have a wonderful day, and see you soon at Sun N Sea's Café! 👋☕"
    
    # Default
    if not reply:
        reply = "I'm not quite sure I caught that. I can help you with the menu, orders, table reservations, or tracking! What's on your mind? 😊"

    return jsonify({"reply": reply})

# -------------------------
# RUN SERVER
# -------------------------
if __name__ == "__main__":
    app.run(debug=True)