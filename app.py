from flask import Flask, render_template, request, redirect, session, jsonify
import sqlite3
import joblib
import numpy as np
import os

app = Flask(__name__)
app.secret_key = "supersecretkey"

# ================= DATABASE CONNECTION =================

def get_connection():
    conn = sqlite3.connect("database.db")
    conn.row_factory = sqlite3.Row
    return conn

# ================= LOAD AI MODEL =================

model = joblib.load("model.pkl")

# ================= LOGIN =================

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form["username"]
        password = request.form["password"]

        conn = get_connection()
        cursor = conn.cursor()

        cursor.execute("SELECT * FROM users WHERE username=? AND password=?",
                       (username, password))
        user = cursor.fetchone()
        conn.close()

        if user:
            session["user"] = user["username"]
            return redirect("/")
        else:
            return render_template("login.html", error="Invalid Credentials")

    return render_template("login.html")    


@app.route("/logout")
def logout():
    session.clear()
    return redirect("/login")

# ================= DASHBOARD =================

@app.route("/")
def dashboard():
    if "user" not in session:
        return redirect("/login")

    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT SUM(units_available) FROM blood_inventory")
    total_units = cursor.fetchone()[0] or 0

    cursor.execute("SELECT COUNT(*) FROM donors WHERE availability_status='Available'")
    active_donors = cursor.fetchone()[0]

    cursor.execute("SELECT COUNT(*) FROM requests")
    pending_requests = cursor.fetchone()[0]

    conn.close()

    return render_template("index.html",
                           total_units=total_units,
                           active_donors=active_donors,
                           pending_requests=pending_requests,
                           user=session["user"])

# ================= INVENTORY =================

@app.route("/inventory")
def inventory():
    if "user" not in session:
        return redirect("/login")

    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM blood_inventory")
    rows = cursor.fetchall()
    conn.close()

    return render_template("inventory.html", inventory=rows, user=session["user"])


@app.route("/add_inventory", methods=["POST"])
def add_inventory():
    if "user" not in session:
        return redirect("/login")

    blood_group = request.form["blood_group"]
    units = request.form["units_available"]
    expiry = request.form["expiry_date"]

    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("""
        INSERT INTO blood_inventory (blood_group, units_available, expiry_date)
        VALUES (?, ?, ?)
    """, (blood_group, units, expiry))

    conn.commit()
    conn.close()

    return redirect("/inventory")

# ================= DONORS =================

@app.route("/donors", methods=["GET", "POST"])
def donors():
    if "user" not in session:
        return redirect("/login")

    conn = get_connection()
    cursor = conn.cursor()

    # Add donor
    if request.method == "POST":
        cursor.execute("""
            INSERT INTO donors (name, age, gender, blood_group, location, contact, availability_status)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (
            request.form["name"],
            request.form["age"],
            request.form["gender"],
            request.form["blood_group"],
            request.form["location"],
            request.form["contact"],
            "Available"
        ))
        conn.commit()

    cursor.execute("SELECT * FROM donors")
    donors = cursor.fetchall()

    total_donors = len(donors)

    available_count = sum(
        1 for donor in donors if donor["availability_status"] == "Available"
    )

    conn.close()

    return render_template(
        "donors.html",
        donors=donors,
        total_donors=total_donors,
        available_count=available_count,
        user=session["user"]
    )


@app.route("/delete_donor/<int:donor_id>", methods=["POST"])
def delete_donor(donor_id):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM donors WHERE id=?", (donor_id,))
    conn.commit()
    conn.close()
    return redirect("/donors")

# ================= REQUESTS =================

@app.route("/request", methods=["GET", "POST"])
def request_blood():
    if "user" not in session:
        return redirect("/login")

    donors = []

    if request.method == "POST":
        hospital = request.form["hospital_name"]
        blood_group = request.form["blood_group"]
        units = request.form["units_required"]

        conn = get_connection()
        cursor = conn.cursor()

        cursor.execute("""
            INSERT INTO requests (hospital_name, blood_group, units_required, request_date, emergency_level)
            VALUES (?, ?, ?, date('now'), ?)
        """, (hospital, blood_group, units, "Medium"))

        cursor.execute("""
            SELECT * FROM donors
            WHERE blood_group=? AND availability_status='Available'
        """, (blood_group,))

        donors = cursor.fetchall()
        conn.commit()
        conn.close()

    return render_template("request.html", donors=donors, user=session["user"])

# ================= AUTO MATCH =================

@app.route("/auto_match/<int:request_id>")
def auto_match(request_id):
    if "user" not in session:
        return redirect("/login")

    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT blood_group FROM requests WHERE id=?", (request_id,))
    request_data = cursor.fetchone()

    if not request_data:
        conn.close()
        return "Request not found"

    blood_group = request_data["blood_group"]

    cursor.execute("""
        SELECT name, blood_group, contact
        FROM donors
        WHERE blood_group=? AND availability_status='Available'
    """, (blood_group,))

    donors = cursor.fetchall()
    conn.close()

    return render_template("matched_donors.html", donors=donors)

# ================= ANALYTICS =================

@app.route("/analytics")
def analytics():
    if "user" not in session:
        return redirect("/login")

    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("""
        SELECT strftime('%m', request_date) AS month,
               SUM(units_required) AS total_units
        FROM requests
        GROUP BY month
        ORDER BY month
    """)

    rows = cursor.fetchall()
    conn.close()

    months = []
    units = []

    for row in rows:
        months.append(row[0])
        units.append(row[1])

    return render_template(
        "analytics.html",
        months=months,
        units=units,
        user=session["user"]
    )

# ================= AI PREDICT =================

@app.route("/predict", methods=["GET", "POST"])
def predict():
    if "user" not in session:
        return redirect("/login")

    prediction = None

    if request.method == "POST":
        blood_type = int(request.form["blood_type"])
        month = int(request.form["month"])

        features = np.array([[blood_type, month]])
        prediction = int(model.predict(features)[0])

    return render_template("predict.html",
                           prediction=prediction,
                           user=session["user"])

# ================= RUN =================

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)