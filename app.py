from flask import Flask, render_template, request, redirect, url_for, session, flash
import sqlite3
from functools import wraps
from pathlib import Path

app = Flask(__name__)
app.secret_key = "change-this-secret-key"
DB = Path(__file__).with_name("dairy.db")

def db():
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    return con

def init_db():
    with db() as con:
        con.executescript("""
        CREATE TABLE IF NOT EXISTS animals (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            tag TEXT UNIQUE NOT NULL,
            name TEXT NOT NULL,
            kind TEXT NOT NULL,
            capacity REAL DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS milk (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            animal_id INTEGER NOT NULL,
            date TEXT NOT NULL,
            morning REAL DEFAULT 0,
            evening REAL DEFAULT 0,
            FOREIGN KEY(animal_id) REFERENCES animals(id)
        );
        CREATE TABLE IF NOT EXISTS sales (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            date TEXT NOT NULL,
            litres REAL NOT NULL,
            rate REAL NOT NULL,
            amount REAL NOT NULL
        );
        CREATE TABLE IF NOT EXISTS expenses (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            date TEXT NOT NULL,
            category TEXT NOT NULL,
            amount REAL NOT NULL
        );
        """)
        if con.execute("SELECT COUNT(*) FROM animals").fetchone()[0] == 0:
            con.executemany(
                "INSERT INTO animals(tag,name,kind,capacity) VALUES(?,?,?,?)",
                [("C001","Gauri","Cow",8),("C002","Lakshmi","Cow",10),
                 ("B001","Savitri","Buffalo",7)]
            )

def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not session.get("logged_in"):
            return redirect(url_for("login"))
        return fn(*args, **kwargs)
    return wrapper

@app.route("/", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        # Demo credentials. Change these before real deployment.
        if request.form.get("username", "").strip() != "admin":
            flash("Incorrect username.")
        elif request.form.get("password", "") != "admin123":
            flash("Incorrect password.")
        else:
            session["logged_in"] = True
            return redirect(url_for("dashboard"))
    return render_template("login.html")

@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))

@app.route("/dashboard")
@login_required
def dashboard():
    with db() as con:
        animals = con.execute("SELECT COUNT(*) FROM animals").fetchone()[0]
        today = con.execute("""
            SELECT COALESCE(SUM(morning+evening),0) FROM milk
            WHERE date = date('now','localtime')
        """).fetchone()[0]
        income = con.execute("""
            SELECT COALESCE(SUM(amount),0) FROM sales
            WHERE date = date('now','localtime')
        """).fetchone()[0]
        expenses = con.execute("""
            SELECT COALESCE(SUM(amount),0) FROM expenses
            WHERE date = date('now','localtime')
        """).fetchone()[0]
    return render_template("dashboard.html", animals=animals, today=today,
                           income=income, profit=income-expenses)

@app.route("/animals", methods=["GET", "POST"])
@login_required
def animals_page():
    with db() as con:
        if request.method == "POST":
            try:
                con.execute("INSERT INTO animals(tag,name,kind,capacity) VALUES(?,?,?,?)",
                    (request.form["tag"].strip(), request.form["name"].strip(),
                     request.form["kind"], float(request.form.get("capacity") or 0)))
                flash("Animal added successfully.")
            except sqlite3.IntegrityError:
                flash("This animal ID already exists.")
            return redirect(url_for("animals_page"))
        rows = con.execute("SELECT * FROM animals ORDER BY id DESC").fetchall()
    return render_template("animals.html", animals=rows)

@app.post("/animals/delete/<int:animal_id>")
@login_required
def delete_animal(animal_id):
    with db() as con:
        con.execute("DELETE FROM milk WHERE animal_id=?", (animal_id,))
        con.execute("DELETE FROM animals WHERE id=?", (animal_id,))
    flash("Animal record deleted.")
    return redirect(url_for("animals_page"))

@app.route("/milk", methods=["GET", "POST"])
@login_required
def milk_page():
    with db() as con:
        if request.method == "POST":
            con.execute("""INSERT INTO milk(animal_id,date,morning,evening)
                           VALUES(?,?,?,?)""",
                (int(request.form["animal_id"]), request.form["date"],
                 float(request.form.get("morning") or 0),
                 float(request.form.get("evening") or 0)))
            flash("Milk record saved successfully.")
            return redirect(url_for("milk_page"))
        animals = con.execute("SELECT * FROM animals ORDER BY tag").fetchall()
        records = con.execute("""
            SELECT milk.*, animals.tag, animals.name,
                   (milk.morning+milk.evening) AS total
            FROM milk JOIN animals ON animals.id=milk.animal_id
            ORDER BY milk.date DESC, milk.id DESC LIMIT 50
        """).fetchall()
    return render_template("milk.html", animals=animals, records=records)

@app.route("/sales", methods=["GET", "POST"])
@login_required
def sales_page():
    with db() as con:
        if request.method == "POST":
            litres = float(request.form["litres"])
            rate = float(request.form["rate"])
            con.execute("INSERT INTO sales(date,litres,rate,amount) VALUES(?,?,?,?)",
                (request.form["date"], litres, rate, litres*rate))
            flash("Sales record saved successfully.")
            return redirect(url_for("sales_page"))
        rows = con.execute("SELECT * FROM sales ORDER BY date DESC, id DESC").fetchall()
    return render_template("sales.html", sales=rows)

@app.route("/reports", methods=["GET", "POST"])
@login_required
def reports_page():
    with db() as con:
        if request.method == "POST":
            con.execute("INSERT INTO expenses(date,category,amount) VALUES(?,?,?)",
                (request.form["date"], request.form["category"],
                 float(request.form["amount"])))
            flash("Expense record saved successfully.")
            return redirect(url_for("reports_page"))
        income = con.execute("SELECT COALESCE(SUM(amount),0) FROM sales").fetchone()[0]
        expenses = con.execute("SELECT COALESCE(SUM(amount),0) FROM expenses").fetchone()[0]
        expense_rows = con.execute("SELECT * FROM expenses ORDER BY date DESC,id DESC LIMIT 30").fetchall()
        milk_total = con.execute("SELECT COALESCE(SUM(morning+evening),0) FROM milk").fetchone()[0]
    return render_template("reports.html", income=income, expenses=expenses,
                           profit=income-expenses, milk_total=milk_total,
                           expense_rows=expense_rows)

if __name__ == "__main__":
    init_db()
    app.run(debug=True)
