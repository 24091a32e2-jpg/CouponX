
from flask import Flask, render_template, request, redirect, url_for, session
from werkzeug.security import generate_password_hash, check_password_hash
from db import get_db_connection

app = Flask(__name__)
app.secret_key = "couponx_secret_key_change_this"


@app.route("/")
def home():
    return render_template("index.html")


@app.route("/register", methods=["GET", "POST"])
def register():

    if request.method == "POST":

        name = request.form["name"]
        email = request.form["email"]
        phone = request.form["phone"]
        password = request.form["password"]

        hashed_password = generate_password_hash(password)

        connection = get_db_connection()
        cursor = connection.cursor()

        try:
            cursor.execute(
                "SELECT id FROM users WHERE email = %s",
                (email,)
            )

            if cursor.fetchone():
                return render_template(
                    "register.html",
                    error="Email already registered."
                )

            cursor.execute(
                """
                INSERT INTO users
                (name, email, phone, password, coins, is_verified)
                VALUES (%s, %s, %s, %s, %s, %s)
                """,
                (name, email, phone, hashed_password, 0, True)
            )

            connection.commit()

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

        email = request.form["email"]
        password = request.form["password"]

        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        try:
            cursor.execute(
                "SELECT * FROM users WHERE email = %s",
                (email,)
            )

            user = cursor.fetchone()

            if user and check_password_hash(user["password"], password):

                session["user_id"] = user["id"]

                return redirect(url_for("dashboard"))

            return render_template(
                "login.html",
                error="Invalid email or password."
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
        cursor.execute(
            """
            SELECT id, name, email, phone, coins, created_at
            FROM users
            WHERE id = %s
            """,
            (session["user_id"],)
        )

        user = cursor.fetchone()

        if not user:
            session.clear()
            return redirect(url_for("login"))

        return render_template("dashboard.html", user=user)

    finally:
        cursor.close()
        connection.close()


@app.route("/upload")
def upload():

    if "user_id" not in session:
        return redirect(url_for("login"))

    return render_template("upload.html")


@app.route("/claim/<coupon_name>")
def claim_coupon(coupon_name):

    if "user_id" not in session:
        return redirect(url_for("login"))

    return render_template(
        "claim.html",
        coupon_name=coupon_name
    )


@app.route("/logout")
def logout():

    session.clear()

    return redirect(url_for("login"))


if __name__ == "__main__":
    app.run(debug=True)
