from flask import Flask, render_template, redirect, url_for, request, session
from flask_login import LoginManager, UserMixin, login_user, logout_user, login_required, current_user
import sqlite3
from werkzeug.security import generate_password_hash, check_password_hash
import razorpay
import random
from flask import session

app = Flask(__name__)
app.secret_key = "secretkey"

# Razorpay
client = razorpay.Client(auth=("YOUR_KEY_ID", "YOUR_SECRET"))

# Login manager
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = "login"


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
        price REAL
    )
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS orders (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        total REAL
    )
    """)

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

    def __init__(self, id, username):
        self.id = id
        self.username = username


@login_manager.user_loader
def load_user(user_id):

    conn = get_db()

    user = conn.execute(
        "SELECT * FROM users WHERE id=?",
        (user_id,)
    ).fetchone()

    conn.close()

    if user:
        return User(user["id"], user["username"])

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

        conn = get_db()

        user = conn.execute(
            "SELECT * FROM users WHERE username=?",
            (username,)
        ).fetchone()

        conn.close()

        if user and check_password_hash(user["password"], password):

            login_user(User(user["id"], user["username"]))

            session["cart"] = {}
            session["role"] = user["role"]   # ⭐ important line

            return redirect(url_for("dashboard"))           

        else:
            return "Invalid Username or Password"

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
@app.route("/dashboard")
@login_required
def dashboard():

    conn = get_db()

    products = conn.execute(
        "SELECT * FROM products"
    ).fetchall()

    conn.close()

    return render_template("dashboard.html", products=products)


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

            product = conn.execute(
                "SELECT * FROM products WHERE id=?",
                (item_id,)
            ).fetchone()

            if product:

                subtotal = product["price"] * qty

                cart_items.append({
                    "product": product,
                    "qty": qty,
                    "subtotal": subtotal
                })

                total += subtotal

    conn.close()

    return render_template(
        "cart.html",
        cart=cart_items,
        total=round(total,2)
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

    id = str(id)   # convert to string because session keys are strings

    if id in cart:
        del cart[id]

    session["cart"] = cart
    session.modified = True

    return redirect(url_for("cart"))
# -------------------------
# PAYMENT
# -------------------------
@app.route("/pay")
@login_required
def pay():

    conn = get_db()

    total = 0

    if "cart" in session:

        for item in session["cart"]:

            product = conn.execute(
                "SELECT * FROM products WHERE id=?",
                (item,)
            ).fetchone()

            if product:
                total += product["price"]

    conn.execute(
        "INSERT INTO orders (user_id,total) VALUES (?,?)",
        (current_user.id,total)
    )

    conn.commit()
    conn.close()

    session.pop("cart", None)

    order = client.order.create({
        "amount": int(total * 100),
        "currency": "INR",
        "payment_capture": 1
    })

    return render_template("pay.html", order=order)

# -------------------------
# USER ORDER HISTORY
# -------------------------
@app.route("/orders")
@login_required
def orders():

    conn = get_db()

    orders = conn.execute(
        "SELECT * FROM orders WHERE user_id=?",
        (current_user.id,)
    ).fetchall()

    conn.close()

    return render_template("orders.html", orders=orders)

# -------------------------
# ADMIN DASHBOARD
# -------------------------
@app.route('/admin')
def admin():

    conn = sqlite3.connect("database.db")
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()

    cur.execute("SELECT * FROM users")
    users = cur.fetchall()

    cur.execute("SELECT * FROM products")
    products = cur.fetchall()

    total_users = len(users)
    total_products = len(products)
    total_orders = 0

    return render_template(
        "admin.html",
        users=users,
        products=products,
        total_users=total_users,
        total_products=total_products,
        total_orders=total_orders
    )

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
        price = request.form.get("price")

        conn.execute(
            "INSERT INTO products (name,price) VALUES (?,?)",
            (name,price)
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
        price = request.form.get("price")

        conn.execute(
            "UPDATE products SET name=?,price=? WHERE id=?",
            (name,price,id)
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
# RUN SERVER
# -------------------------
if __name__ == "__main__":
    app.run(debug=True)