
from flask import Flask, render_template, request, redirect, url_for, session, flash
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import date
from db import get_db_connection

app = Flask(__name__)
app.secret_key = "couponx_secret_key_change_this"


@app.route("/")
def home():
    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)
    try:
        cursor.execute("""
            SELECT c.*, u.name AS uploader_name
            FROM coupons c
            JOIN users u ON c.uploaded_by = u.id
            WHERE c.expiry_date >= CURDATE()
            ORDER BY c.created_at DESC
        """)
        coupons = cursor.fetchall()
        return render_template("index.html", coupons=coupons)
    finally:
        cursor.close()
        connection.close()


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form["name"].strip()
        email = request.form["email"].strip()
        phone = request.form["phone"].strip()
        password = request.form["password"]
        hashed_password = generate_password_hash(password)

        connection = get_db_connection()
        cursor = connection.cursor()
        try:
            cursor.execute(
                "SELECT id FROM users WHERE email = %s", (email,)
            )
            if cursor.fetchone():
                return render_template(
                    "register.html", error="Email already registered."
                )

            cursor.execute("""
                INSERT INTO users
                (name, email, phone, password, coins, is_verified)
                VALUES (%s, %s, %s, %s, %s, %s)
            """, (name, email, phone, hashed_password, 0, True))

            connection.commit()
            flash("Registration successful! Please log in.", "success")
            return redirect(url_for("login"))

        except Exception as e:
            connection.rollback()
            print("Registration Error:", e)
            return render_template(
                "register.html",
                error="Registration failed. Please try again."
            )
        finally:
            cursor.close()
            connection.close()

    return render_template("register.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form["email"].strip()
        password = request.form["password"]

        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)
        try:
            cursor.execute(
                "SELECT * FROM users WHERE email = %s", (email,)
            )
            user = cursor.fetchone()

            if user and check_password_hash(user["password"], password):
                session["user_id"] = user["id"]
                flash("Welcome back!", "success")
                return redirect(url_for("dashboard"))

            return render_template(
                "login.html", error="Invalid email or password."
            )
        finally:
            cursor.close()
            connection.close()

    return render_template("login.html")


@app.route("/dashboard")
def dashboard():
    if "user_id" not in session:
        return redirect(url_for("login"))

    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)
    try:
        cursor.execute("""
            SELECT id, name, email, phone, coins, created_at
            FROM users WHERE id = %s
        """, (session["user_id"],))
        user = cursor.fetchone()

        if not user:
            session.clear()
            return redirect(url_for("login"))

        cursor.execute("""
            SELECT c.*, COUNT(cc.id) AS total_claims
            FROM coupons c
            LEFT JOIN coupon_claims cc ON c.id = cc.coupon_id
            WHERE c.uploaded_by = %s
            GROUP BY c.id
            ORDER BY c.created_at DESC
        """, (session["user_id"],))
        uploaded_coupons = cursor.fetchall()

        cursor.execute("""
            SELECT c.*, cc.claimed_at, u.name AS uploader_name
            FROM coupon_claims cc
            JOIN coupons c ON cc.coupon_id = c.id
            JOIN users u ON c.uploaded_by = u.id
            WHERE cc.user_id = %s
            ORDER BY cc.claimed_at DESC
        """, (session["user_id"],))
        claimed_coupons = cursor.fetchall()

        return render_template(
            "dashboard.html",
            user=user,
            uploaded_coupons=uploaded_coupons,
            claimed_coupons=claimed_coupons
        )
    finally:
        cursor.close()
        connection.close()


@app.route("/upload", methods=["GET", "POST"])
def upload():
    if "user_id" not in session:
        flash("Please log in to upload a coupon.", "error")
        return redirect(url_for("login"))

    if request.method == "POST":
        title = request.form["title"].strip()
        brand = request.form["brand"].strip()
        category = request.form["category"]
        description = request.form["description"].strip()
        coupon_code = request.form["coupon_code"].strip()
        expiry_date = request.form["expiry_date"]

        if not all([title, brand, category, coupon_code, expiry_date]):
            flash("Please fill in all required fields.", "error")
            return redirect(url_for("upload"))

        try:
            expiry = date.fromisoformat(expiry_date)
            if expiry < date.today():
                flash("Expiry date must be in the future.", "error")
                return redirect(url_for("upload"))
        except ValueError:
            flash("Please enter a valid expiry date.", "error")
            return redirect(url_for("upload"))

        connection = get_db_connection()
        cursor = connection.cursor()
        try:
            cursor.execute("""
                INSERT INTO coupons
                (title, brand, category, description,
                 coupon_code, expiry_date, uploaded_by)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
            """, (
                title, brand, category, description,
                coupon_code, expiry_date, session["user_id"]
            ))
            connection.commit()
            flash("Your coupon has been uploaded successfully!", "success")
            return redirect(url_for("dashboard"))

        except Exception as e:
            connection.rollback()
            print("Coupon Upload Error:", e)
            flash("Unable to upload coupon. Please try again.", "error")
        finally:
            cursor.close()
            connection.close()

    return render_template(
        "upload.html",
        today=date.today().isoformat()
    )


@app.route("/claim/<int:coupon_id>", methods=["GET", "POST"])
def claim_coupon(coupon_id):
    if "user_id" not in session:
        flash("Please log in to claim a coupon.", "error")
        return redirect(url_for("login"))

    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)
    try:
        cursor.execute("""
            SELECT c.*, u.name AS uploader_name
            FROM coupons c
            JOIN users u ON c.uploaded_by = u.id
            WHERE c.id = %s
        """, (coupon_id,))
        coupon = cursor.fetchone()

        if not coupon:
            flash("Coupon not found.", "error")
            return redirect(url_for("home"))

        if coupon["expiry_date"] < date.today():
            flash("This coupon has expired.", "error")
            return redirect(url_for("home"))

        if coupon["uploaded_by"] == session["user_id"]:
            flash("You cannot claim your own coupon.", "error")
            return redirect(url_for("home"))

        cursor.execute("""
            SELECT id FROM coupon_claims
            WHERE coupon_id = %s AND user_id = %s
        """, (coupon_id, session["user_id"]))
        already_claimed = cursor.fetchone()

        if request.method == "POST":
            if already_claimed:
                flash("You have already claimed this coupon.", "error")
                return redirect(
                    url_for("claim_coupon", coupon_id=coupon_id)
                )

            try:
                cursor.execute("""
                    INSERT INTO coupon_claims (coupon_id, user_id)
                    VALUES (%s, %s)
                """, (coupon_id, session["user_id"]))

                cursor.execute("""
                    UPDATE users SET coins = coins + 5
                    WHERE id = %s
                """, (coupon["uploaded_by"],))

                connection.commit()
                flash(
                    "Coupon claimed successfully! The uploader earned 5 coins.",
                    "success"
                )
                return redirect(
                    url_for("claim_coupon", coupon_id=coupon_id)
                )

            except Exception as e:
                connection.rollback()
                print("Coupon Claim Error:", e)
                flash("Unable to claim coupon. Please try again.", "error")

        return render_template(
            "claim.html",
            coupon=coupon,
            already_claimed=already_claimed is not None
        )
    finally:
        cursor.close()
        connection.close()


@app.route("/logout")
def logout():
    session.clear()
    flash("You have logged out successfully.", "success")
    return redirect(url_for("login"))


if __name__ == "__main__":
    app.run(debug=True)
