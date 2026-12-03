import csv
import os
import json
import hashlib
import re
import secrets
import sqlite3
from functools import wraps
from werkzeug.security import generate_password_hash, check_password_hash
from io import BytesIO
from pathlib import Path

from flask import Flask, render_template, send_file, request, redirect, url_for, flash, session
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak

try:
    import pandas as pd
except ImportError:
    pd = None

app = Flask(__name__)
app.secret_key = os.environ.get("FLASK_SECRET_KEY", secrets.token_hex(32))

BASE_DATA = Path(app.root_path) / "data" / "sample_statewise_e_plastic_waste.csv"
UPLOAD_DIR = Path(app.root_path) / "data" / "uploads"
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
DATABASE = Path(app.root_path) / "data" / "e_plastic_app.db"

REQUIRED_COLUMNS = {"Year", "Plastic_Waste_Tons"}


def get_db():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    DATABASE.parent.mkdir(parents=True, exist_ok=True)
    with get_db() as conn:
        conn.execute("""CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL UNIQUE COLLATE NOCASE,
            email TEXT UNIQUE COLLATE NOCASE,
            password_hash TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )""")
        # Migrate existing installations created before email was added.
        user_columns = {row[1] for row in conn.execute("PRAGMA table_info(users)").fetchall()}
        if "email" not in user_columns:
            conn.execute("ALTER TABLE users ADD COLUMN email TEXT")
        conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_users_email_unique ON users(email COLLATE NOCASE)")
        conn.execute("""CREATE TABLE IF NOT EXISTS volunteers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL, age INTEGER NOT NULL, area TEXT NOT NULL,
            contact_number TEXT NOT NULL, email TEXT NOT NULL UNIQUE COLLATE NOCASE,
            password_hash TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'Pending',
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )""")
        volunteer_columns = {row[1] for row in conn.execute("PRAGMA table_info(volunteers)").fetchall()}
        if "status" not in volunteer_columns:
            conn.execute("ALTER TABLE volunteers ADD COLUMN status TEXT NOT NULL DEFAULT 'Pending'")
        conn.execute("""CREATE TABLE IF NOT EXISTS activity_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT, actor TEXT NOT NULL, action TEXT NOT NULL,
            details TEXT NOT NULL DEFAULT '', ip_address TEXT, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )""")
        user_columns = {row[1] for row in conn.execute("PRAGMA table_info(users)").fetchall()}
        if "role" not in user_columns:
            conn.execute("ALTER TABLE users ADD COLUMN role TEXT NOT NULL DEFAULT 'user'")
        conn.execute("""CREATE TABLE IF NOT EXISTS analysis_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            state TEXT NOT NULL,
            year INTEGER NOT NULL,
            metrics_json TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(user_id) REFERENCES users(id)
        )""")
        conn.execute("""CREATE TABLE IF NOT EXISTS volunteer_area_submissions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            volunteer_id INTEGER NOT NULL,
            area TEXT NOT NULL,
            location_details TEXT NOT NULL,
            collected_date TEXT NOT NULL,
            waste_amount REAL,
            notes TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(volunteer_id) REFERENCES volunteers(id)
        )""")


def log_activity(actor, action, details=""):
    try:
        with get_db() as conn:
            conn.execute("INSERT INTO activity_logs(actor, action, details, ip_address) VALUES(?,?,?,?)",
                        (actor or "anonymous", action, details, request.remote_addr))
    except Exception:
        pass


def admin_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("user_id"):
            return redirect(url_for("login", next=request.path))
        if session.get("role") != "admin":
            flash("Administrator access is required.", "error")
            return redirect(url_for("home"))
        return view(*args, **kwargs)
    return wrapped


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        # Regular users and approved volunteers can use the shared analytics workspace.
        if not session.get("user_id") and not session.get("volunteer_id"):
            endpoint = "volunteer_login" if request.path.startswith("/volunteers") else "login"
            return redirect(url_for(endpoint, next=request.path))
        return view(*args, **kwargs)
    return wrapped


def volunteer_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("volunteer_id"):
            return redirect(url_for("volunteer_login", next=request.path))
        return view(*args, **kwargs)
    return wrapped


init_db()


def active_data_path():
    """Return the most recently uploaded CSV, or the bundled sample dataset."""
    uploaded = sorted(UPLOAD_DIR.glob("*.csv"), key=lambda p: p.stat().st_mtime, reverse=True)
    return uploaded[0] if uploaded else BASE_DATA


def read_dataset(path=None):
    path = path or active_data_path()
    with open(path, newline="", encoding="utf-8-sig") as data_file:
        rows = list(csv.DictReader(data_file))
    if not rows:
        raise ValueError("The CSV file is empty.")
    if not REQUIRED_COLUMNS.issubset(rows[0].keys()):
        missing = ", ".join(sorted(REQUIRED_COLUMNS - set(rows[0].keys())))
        raise ValueError(f"Missing required column(s): {missing}")
    return rows, path


def number(row, key, default=0.0):
    try:
        return float(row.get(key, default) or default)
    except (TypeError, ValueError):
        return default


def dataset_metrics(rows):
    latest = max(rows, key=lambda r: number(r, "Year"))
    total_waste = sum(number(r, "Plastic_Waste_Tons") for r in rows)
    latest_waste = number(latest, "Plastic_Waste_Tons")
    latest_recycled = number(latest, "Recycled_Tons")
    latest_landfilled = number(latest, "Landfilled_Tons")

    if latest_recycled or latest_landfilled:
        recycling_rate = latest_recycled / latest_waste * 100 if latest_waste else 0
        landfill_avoided = latest_recycled
        recovery_efficiency = latest_recycled / (latest_recycled + latest_landfilled) * 100 if (latest_recycled + latest_landfilled) else 0
        contamination = max(0, 100 - recycling_rate)
    else:
        recycling_rate = 0
        landfill_avoided = 0
        recovery_efficiency = 0
        contamination = 0

    years = [int(number(r, "Year")) for r in rows if number(r, "Year")]
    return {
        "latest_year": max(years) if years else "—",
        "total_waste": total_waste,
        "latest_waste": latest_waste,
        "recycled": latest_recycled,
        "landfilled": latest_landfilled,
        "recycling_rate": recycling_rate,
        "landfill_avoided": landfill_avoided,
        "recovery_efficiency": recovery_efficiency,
        "contamination": contamination,
        "material_purity": recycling_rate,
        "row_count": len(rows),
        "columns": list(rows[0].keys()),
    }


def build_waste_forecast(rows):
    yearly_waste = [(int(number(row, "Year")), number(row, "Plastic_Waste_Tons")) for row in rows if number(row, "Year")]
    yearly_waste.sort()
    if len(yearly_waste) < 2:
        return [], 0

    mean_year = sum(year for year, _ in yearly_waste) / len(yearly_waste)
    mean_waste = sum(waste for _, waste in yearly_waste) / len(yearly_waste)
    year_variance = sum((year - mean_year) ** 2 for year, _ in yearly_waste)
    slope = 0 if year_variance == 0 else sum(
        (year - mean_year) * (waste - mean_waste) for year, waste in yearly_waste
    ) / year_variance

    last_year = max(year for year, _ in yearly_waste)
    forecast = [{"year": year, "tons": max(0, round(mean_waste + slope * (year - mean_year)))} for year in range(last_year + 1, last_year + 6)]
    maximum_forecast = max((item["tons"] for item in forecast), default=1)
    for item in forecast:
        item["bar_width"] = round(item["tons"] / maximum_forecast * 100) if maximum_forecast else 0
    return forecast, round(slope)


def page_data():
    rows, path = read_dataset()
    metrics = dataset_metrics(rows)
    waste_forecast, annual_trend = build_waste_forecast(rows)
    yearly_data = sorted([{
        "year": int(number(r, "Year")),
        "waste": number(r, "Plastic_Waste_Tons"),
        "recycled": number(r, "Recycled_Tons"),
        "landfilled": number(r, "Landfilled_Tons"),
    } for r in rows if number(r, "Year")], key=lambda x: x["year"])
    maximum = max((item["waste"] for item in yearly_data), default=1)
    for item in yearly_data:
        item["bar_width"] = round(item["waste"] / maximum * 100) if maximum else 0
    return {
        "metrics": metrics,
        "waste_forecast": waste_forecast,
        "annual_trend": annual_trend,
        "data_filename": path.name,
        "yearly_data": yearly_data,
    }


@app.context_processor
def dashboard_context():
    return {
        "description": "A visual workspace for monitoring e-plastic waste, recycling performance and sustainability.",
        "eyebrow": "Sustainability analytics",
    }


@app.route("/login", methods=["GET", "POST"])
def login():
    if session.get("volunteer_id"):
        return redirect(url_for("volunteer_dashboard"))
    if session.get("user_id"):
        return redirect(url_for("home"))
    error = None
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        with get_db() as conn:
            user = conn.execute("SELECT id, username, password_hash FROM users WHERE username = ?", (username,)).fetchone()
        if user and check_password_hash(user["password_hash"], password):
            session.clear()
            session["user_id"] = user["id"]
            session["username"] = user["username"]
            with get_db() as conn:
                role_row = conn.execute("SELECT role FROM users WHERE id=?", (user["id"],)).fetchone()
            session["role"] = role_row["role"] if role_row else "user"
            log_activity(user["username"], "LOGIN", "Successful login")
            target = request.args.get("next", "")
            if not target.startswith("/") or target.startswith("//"):
                target = url_for("home")
            return redirect(target)
        error = "Invalid username or password. Please try again."
    return render_template("auth.html", mode="login", error=error)


@app.route("/register", methods=["GET", "POST"])
def register():
    if session.get("volunteer_id"):
        return redirect(url_for("volunteer_dashboard"))
    if session.get("user_id"):
        return redirect(url_for("home"))
    error = None
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")
        if not re.fullmatch(r"[A-Za-z]{3,30}", username):
            error = "Username must contain only English letters (A-Z), with 3–30 characters."
        elif not re.fullmatch(r"[A-Za-z0-9]+@gmail\.com", email, flags=re.IGNORECASE):
            error = "Enter a valid Gmail address using only letters and numbers before @gmail.com (example: user123@gmail.com)."
        elif len(password) < 8:
            error = "Password must contain at least 8 characters."
        elif password != confirm_password:
            error = "Passwords do not match."
        else:
            try:
                with get_db() as conn:
                    conn.execute("INSERT INTO users (username, email, password_hash) VALUES (?, ?, ?)",
                                 (username, email, generate_password_hash(password)))
                log_activity(username, "ACCOUNT_CREATED", "User account registered")
                flash("Account created successfully. You can now log in.", "success")
                return redirect(url_for("login"))
            except sqlite3.IntegrityError:
                with get_db() as conn:
                    existing_username = conn.execute("SELECT 1 FROM users WHERE username = ?", (username,)).fetchone()
                    existing_email = conn.execute("SELECT 1 FROM users WHERE email = ? COLLATE NOCASE", (email,)).fetchone()
                if existing_username:
                    error = "That username is already registered. Choose another one."
                elif existing_email:
                    error = "That Gmail address is already registered. Use another address."
                else:
                    error = "Could not create the account. Please check your details and try again."
    return render_template("auth.html", mode="register", error=error)


@app.route("/volunteers/register", methods=["GET", "POST"])
def volunteer_register():
    error = None
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        age_raw = request.form.get("age", "").strip()
        area = request.form.get("area", "").strip()
        contact = request.form.get("contact_number", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        try: age = int(age_raw)
        except ValueError: age = 0
        if not name or not area or not re.fullmatch(r"[+0-9() -]{7,20}", contact) or not re.fullmatch(r"[^@]+@[^@]+\.[^@]+", email) or not 18 <= age <= 100 or len(password) < 8:
            error = "Enter valid details. Age must be 18–100 and password at least 8 characters."
        else:
            try:
                with get_db() as conn:
                    conn.execute("INSERT INTO volunteers(name,age,area,contact_number,email,password_hash) VALUES(?,?,?,?,?,?)",
                        (name, age, area, contact, email, generate_password_hash(password)))
                log_activity(name, "VOLUNTEER_REGISTERED", f"Volunteer registration: {email}")
                flash("Volunteer registration submitted successfully.", "success")
                return redirect(url_for("awareness"))
            except sqlite3.IntegrityError:
                error = "This email is already registered as a volunteer."
    return render_template("volunteer_register.html", title="Volunteer Registration", active="awareness", error=error)

@app.route("/volunteers/login", methods=["GET", "POST"])
def volunteer_login():
    if session.get("volunteer_id"):
        return redirect(url_for("volunteer_dashboard"))
    if session.get("user_id"):
        return redirect(url_for("home"))
    error = None
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        with get_db() as conn:
            volunteer = conn.execute(
                "SELECT id, name, email, password_hash, status FROM volunteers WHERE email = ?",
                (email,)
            ).fetchone()
        if volunteer and check_password_hash(volunteer["password_hash"], password):
            if volunteer["status"] not in {"Approved", "Active"}:
                error = "Your volunteer account is pending approval or inactive. Please contact the administrator."
            else:
                session.clear()
                session["volunteer_id"] = volunteer["id"]
                session["volunteer_name"] = volunteer["name"]
                session["volunteer_email"] = volunteer["email"]
                session["role"] = "volunteer"
                log_activity(volunteer["name"], "VOLUNTEER_LOGIN", "Successful volunteer login")
                return redirect(url_for("volunteer_dashboard"))
        else:
            error = "Invalid email or password."
    return render_template("volunteer_login.html", title="Volunteer Login", error=error)


@app.route("/volunteers/dashboard")
@volunteer_required
def volunteer_dashboard():
    return render_template(
        "volunteer_dashboard.html",
        title="Volunteer Dashboard",
        active="volunteer-dashboard",
        volunteer_name=session.get("volunteer_name", "Volunteer"),
        volunteer_email=session.get("volunteer_email", "")
    )


@app.route("/volunteers/area-details", methods=["GET", "POST"])
@volunteer_required
def volunteer_area_details():
    error = None
    if request.method == "POST":
        area = request.form.get("area", "").strip()
        location_details = request.form.get("location_details", "").strip()
        collected_date = request.form.get("collected_date", "").strip()
        waste_raw = request.form.get("waste_amount", "").strip()
        notes = request.form.get("notes", "").strip()
        try:
            waste_amount = float(waste_raw) if waste_raw else None
            if waste_amount is not None and waste_amount < 0:
                raise ValueError
            if not area or not location_details or not collected_date:
                raise ValueError
        except ValueError:
            error = "Enter an area, location details, a valid date, and a non-negative waste amount."
        if not error:
            with get_db() as conn:
                conn.execute("""INSERT INTO volunteer_area_submissions
                    (volunteer_id, area, location_details, collected_date, waste_amount, notes)
                    VALUES (?, ?, ?, ?, ?, ?)""",
                    (session["volunteer_id"], area, location_details, collected_date, waste_amount, notes))
            flash("Your area details were submitted successfully.", "success")
            return redirect(url_for("volunteer_area_details"))
    with get_db() as conn:
        submissions = conn.execute("""SELECT area, location_details, collected_date, waste_amount, notes, created_at
            FROM volunteer_area_submissions WHERE volunteer_id = ? ORDER BY id DESC""",
            (session["volunteer_id"],)).fetchall()
    return render_template("volunteer_area_details.html", title="Volunteer Area Details", active="volunteer-area",
                           error=error, submissions=submissions)


@app.route("/volunteers/logout")
def volunteer_logout():
    session.pop("volunteer_id", None)
    session.pop("volunteer_name", None)
    session.pop("volunteer_email", None)
    session.pop("role", None)
    flash("You have been logged out.", "success")
    return redirect(url_for("volunteer_login"))


@app.route("/volunteers/report")
@admin_required
def volunteer_report():
    with get_db() as conn:
        volunteers = conn.execute("SELECT name,age,area,contact_number,email,created_at FROM volunteers ORDER BY id DESC").fetchall()
    return render_template("volunteer_report.html", title="Volunteer Registration Report", active="awareness", volunteers=volunteers)

@app.route("/volunteers/report.csv")
@admin_required
def download_volunteer_report():
    with get_db() as conn:
        rows = conn.execute("SELECT name,age,area,contact_number,email FROM volunteers ORDER BY id DESC").fetchall()
    output = BytesIO()
    # CSV bytes
    import io
    text = io.StringIO()
    writer = csv.writer(text)
    writer.writerow(["Name","Age","Area","Contact Number","Email"])
    writer.writerows([tuple(r) for r in rows])
    return send_file(BytesIO(text.getvalue().encode("utf-8-sig")), mimetype="text/csv", as_attachment=True, download_name="volunteer_registration_report.csv")

@app.route("/admin")
@admin_required
def admin_dashboard():
    with get_db() as conn:
        volunteers = conn.execute("SELECT id,name,age,area,contact_number,email,status,created_at FROM volunteers ORDER BY id DESC").fetchall()
        logs = conn.execute("SELECT actor,action,details,ip_address,created_at FROM activity_logs ORDER BY id DESC LIMIT 500").fetchall()
        user_count = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
    return render_template("admin.html", title="Admin Control Center", active="admin", volunteers=volunteers,
                           logs=logs, user_count=user_count)


@app.route("/admin/volunteers/<int:volunteer_id>/status", methods=["POST"])
@admin_required
def admin_volunteer_status(volunteer_id):
    status = request.form.get("status", "").strip()
    if status not in {"Pending", "Approved", "Active", "Inactive", "Completed"}:
        flash("Invalid volunteer status.", "error")
    else:
        with get_db() as conn:
            conn.execute("UPDATE volunteers SET status=? WHERE id=?", (status, volunteer_id))
        log_activity(session.get("username"), "VOLUNTEER_STATUS_UPDATED", f"Volunteer #{volunteer_id} set to {status}")
        flash("Volunteer status updated.", "success")
    return redirect(url_for("admin_dashboard") + "#volunteers")


@app.route("/admin/activity.csv")
@admin_required
def download_activity_logs():
    with get_db() as conn:
        rows = conn.execute("SELECT actor,action,details,ip_address,created_at FROM activity_logs ORDER BY id DESC").fetchall()
    output = __import__("io").StringIO()
    writer = csv.writer(output)
    writer.writerow(["Actor", "Action", "Details", "IP Address", "Timestamp"])
    writer.writerows([tuple(row) for row in rows])
    return send_file(BytesIO(output.getvalue().encode("utf-8-sig")), mimetype="text/csv", as_attachment=True,
                     download_name="activity_logs.csv")


@app.route("/logout")
def logout():
    if session.get("username"):
        log_activity(session.get("username"), "LOGOUT", "User logged out")
    session.clear()
    flash("You have been logged out.", "success")
    return redirect(url_for("login"))


@app.route("/state-analysis", methods=["GET", "POST"])
@login_required
def state_analysis():
    rows, path = read_dataset()
    state_column = any("State" in row for row in rows)
    states = sorted({str(row.get("State", "")).strip() for row in rows if str(row.get("State", "")).strip()}) if state_column else []
    years = sorted({int(number(row, "Year")) for row in rows if number(row, "Year")}, reverse=True)
    selected_state = request.form.get("state", "").strip() if request.method == "POST" else ""
    selected_year_raw = request.form.get("year", "") if request.method == "POST" else ""
    try:
        selected_year = int(selected_year_raw) if selected_year_raw else None
    except ValueError:
        selected_year = None
    results, totals, history, monthly = [], {}, [], []
    if request.method == "POST":
        if selected_state not in states or selected_year not in years:
            flash("Select a valid state and year.", "error")
        else:
            results = [row for row in rows if str(row.get("State", "")).strip() == selected_state and int(number(row, "Year")) == selected_year]
            numeric_columns = [key for key in results[0].keys() if key not in {"State", "Year"} and any(str(r.get(key, "")).strip() for r in results)] if results else []
            for key in numeric_columns:
                vals = []
                for row in results:
                    try:
                        vals.append(float(str(row.get(key, "")).replace(",", "")))
                    except (ValueError, TypeError):
                        pass
                if vals:
                    totals[key] = round(sum(vals), 2)
            month_key = next((k for k in results[0].keys() if k.lower() in {"month", "month_name", "monthnumber"}), None) if results else None
            if month_key:
                monthly_map = {}
                for row in results:
                    label = str(row.get(month_key, "")).strip()
                    if label:
                        monthly_map[label] = monthly_map.get(label, 0) + number(row, "Plastic_Waste_Tons")
                monthly = [{"month": k, "waste": round(v, 2)} for k, v in monthly_map.items()]
            if results:
                log_activity(session.get("username") or session.get("volunteer_name"), "STATE_ANALYSIS", f"Analyzed {selected_state}, {selected_year}")
                if session.get("user_id"):
                    with get_db() as conn:
                        conn.execute("INSERT INTO analysis_history (user_id, state, year, metrics_json) VALUES (?, ?, ?, ?)",
                                     (session["user_id"], selected_state, selected_year, json.dumps(totals)))
    if session.get("user_id"):
        with get_db() as conn:
            history_rows = conn.execute("SELECT state, year, metrics_json, created_at FROM analysis_history WHERE user_id = ? ORDER BY id DESC LIMIT 12", (session["user_id"],)).fetchall()
    else:
        history_rows = []
    for item in history_rows:
        history.append({"state": item["state"], "year": item["year"], "metrics": json.loads(item["metrics_json"]), "created_at": item["created_at"]})
    return render_template("state_analysis.html", title="State-wise Analysis", active="state-analysis",
                           states=states, years=years, selected_state=selected_state, selected_year=selected_year,
                           results=results, totals=totals, history=history, monthly=monthly, has_state_column=state_column,
                           data_filename=path.name)


@app.route("/analysis-history/clear", methods=["POST"])
@login_required
def clear_analysis_history():
    if not session.get("user_id"):
        flash("Analysis history is available for registered user accounts only.", "error")
        return redirect(url_for("state_analysis"))
    with get_db() as conn:
        conn.execute("DELETE FROM analysis_history WHERE user_id = ?", (session["user_id"],))
    flash("Your saved analysis history was cleared.", "success")
    return redirect(url_for("state_analysis"))


@app.route("/")
@app.route("/dashboard")
@login_required
def home():
    return render_template("index.html", title="Dashboard Overview", active="overview", **page_data())


@app.route("/upload", methods=["GET", "POST"])
@login_required
def upload_data():
    if request.method == "POST":
        uploaded = request.files.get("csv_file")
        if not uploaded or not uploaded.filename:
            flash("Please choose a CSV or Excel file.", "error")
            return redirect(url_for("upload_data"))
        filename = uploaded.filename.lower()
        if not (filename.endswith(".csv") or filename.endswith(".xlsx") or filename.endswith(".xls")):
            flash("Supported formats are CSV, XLSX and XLS.", "error")
            return redirect(url_for("upload_data"))
        try:
            if filename.endswith(".csv"):
                content = uploaded.stream.read().decode("utf-8-sig")
                rows = list(csv.DictReader(content.splitlines()))
                if not rows:
                    raise ValueError("The file is empty.")
                fieldnames = list(rows[0].keys())
            else:
                if pd is None:
                    raise ValueError("Excel support requires pandas and openpyxl. Install requirements.txt.")
                frame = pd.read_excel(uploaded)
                if frame.empty:
                    raise ValueError("The file is empty.")
                frame = frame.where(frame.notna(), "")
                fieldnames = [str(c).strip() for c in frame.columns]
                frame.columns = fieldnames
                rows = frame.to_dict(orient="records")
            normalized = {str(k).strip(): v for k, v in rows[0].items()}
            if not {"Year", "State"}.issubset(set(fieldnames)):
                raise ValueError("Required columns: State and Year. Include Plastic_Waste_Tons for waste analysis.")
            if "Plastic_Waste_Tons" not in fieldnames:
                raise ValueError("Required column missing: Plastic_Waste_Tons.")
            target = UPLOAD_DIR / "current_dataset.csv"
            with open(target, "w", newline="", encoding="utf-8") as handle:
                writer = csv.DictWriter(handle, fieldnames=fieldnames)
                writer.writeheader()
                for row in rows:
                    writer.writerow({str(k).strip(): ("" if v is None else v) for k, v in row.items()})
            checked_rows, _ = read_dataset(target)
            if not checked_rows:
                raise ValueError("No data rows found.")
        except Exception as exc:
            (UPLOAD_DIR / "current_dataset.csv").unlink(missing_ok=True)
            flash(str(exc), "error")
            return redirect(url_for("upload_data"))
        flash(f"Dataset uploaded successfully: {len(checked_rows)} rows loaded.", "success")
        return redirect(url_for("state_analysis"))
    current = active_data_path()
    return render_template("upload.html", title="Upload Data", active="upload", data_filename=current.name)


@app.route("/trends")
@login_required
def trends():
    return render_template("trends.html", title="Trend Analysis", active="trends", **page_data())


@app.route("/quality")
@login_required
def quality():
    return render_template("quality.html", title="Quality Analysis", active="quality", **page_data())


@app.route("/prediction")
@login_required
def prediction():
    return render_template("prediction.html", title="Waste Prediction", active="prediction", **page_data())


@app.route("/awareness")
@login_required
def awareness():
    return render_template("awareness.html", title="Awareness Center", active="awareness", **page_data())


@app.route("/downloads")
@login_required
def downloads():
    return render_template("downloads.html", title="Downloads", active="downloads", **page_data())


@app.route("/download/report")
@login_required
def download_report():
    """Generate a real PDF report from the currently active uploaded dataset."""
    rows, path = read_dataset()
    metrics = dataset_metrics(rows)
    waste_forecast, annual_trend = build_waste_forecast(rows)

    pdf_buffer = BytesIO()
    doc = SimpleDocTemplate(
        pdf_buffer,
        pagesize=A4,
        rightMargin=18 * mm,
        leftMargin=18 * mm,
        topMargin=18 * mm,
        bottomMargin=18 * mm,
        title="E-Plastic Waste Analysis Report",
        author="E-Plastic Dashboard",
    )
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "ReportTitle", parent=styles["Title"], fontSize=22, leading=27,
        alignment=TA_CENTER, textColor=colors.HexColor("#0f766e"), spaceAfter=8
    )
    subtitle_style = ParagraphStyle(
        "Subtitle", parent=styles["Normal"], fontSize=9, leading=13,
        alignment=TA_CENTER, textColor=colors.HexColor("#64748b"), spaceAfter=18
    )
    section_style = ParagraphStyle(
        "Section", parent=styles["Heading2"], fontSize=14, leading=18,
        textColor=colors.HexColor("#0f766e"), spaceBefore=12, spaceAfter=8
    )
    body_style = ParagraphStyle(
        "Body", parent=styles["BodyText"], fontSize=9.5, leading=14,
        textColor=colors.HexColor("#334155")
    )

    story = [
        Paragraph("E-PLASTIC WASTE ANALYSIS", title_style),
        Paragraph("Dashboard-generated report based on the currently uploaded CSV dataset", subtitle_style),
        Paragraph("Dataset summary", section_style),
    ]

    summary = [
        ["Source dataset", path.name],
        ["Records", f"{metrics['row_count']:,}"],
        ["Latest year", str(metrics['latest_year'])],
        ["Latest plastic waste", f"{metrics['latest_waste']:,.0f} tons"],
        ["Recycling rate", f"{metrics['recycling_rate']:.1f}%"],
        ["Landfill avoided / recycled", f"{metrics['landfill_avoided']:,.0f} tons"],
        ["Recovery efficiency", f"{metrics['recovery_efficiency']:.1f}%"],
        ["Material purity", f"{metrics['material_purity']:.1f}%"],
        ["Contamination / remaining stream", f"{metrics['contamination']:.1f}%"],
    ]
    table = Table(summary, colWidths=[72 * mm, 90 * mm])
    table.setStyle(TableStyle([
        ("BACKGROUND", (0,0), (0,-1), colors.HexColor("#ecfdf5")),
        ("TEXTCOLOR", (0,0), (0,-1), colors.HexColor("#115e59")),
        ("FONTNAME", (0,0), (0,-1), "Helvetica-Bold"),
        ("FONTNAME", (1,0), (1,-1), "Helvetica"),
        ("FONTSIZE", (0,0), (-1,-1), 9),
        ("GRID", (0,0), (-1,-1), 0.4, colors.HexColor("#cbd5e1")),
        ("VALIGN", (0,0), (-1,-1), "MIDDLE"),
        ("TOPPADDING", (0,0), (-1,-1), 7),
        ("BOTTOMPADDING", (0,0), (-1,-1), 7),
    ]))
    story += [table, Spacer(1, 10), Paragraph("Five-year waste prediction", section_style)]

    forecast_data = [["Year", "Predicted plastic waste (tons)"]] + [
        [str(item["year"]), f"{item['tons']:,}"] for item in waste_forecast
    ]
    if len(forecast_data) == 1:
        forecast_data.append(["—", "Not enough historical data"])
    forecast_table = Table(forecast_data, colWidths=[55 * mm, 107 * mm])
    forecast_table.setStyle(TableStyle([
        ("BACKGROUND", (0,0), (-1,0), colors.HexColor("#0f766e")),
        ("TEXTCOLOR", (0,0), (-1,0), colors.white),
        ("FONTNAME", (0,0), (-1,0), "Helvetica-Bold"),
        ("GRID", (0,0), (-1,-1), 0.4, colors.HexColor("#cbd5e1")),
        ("FONTSIZE", (0,0), (-1,-1), 9),
        ("ALIGN", (0,0), (-1,-1), "CENTER"),
        ("TOPPADDING", (0,0), (-1,-1), 7),
        ("BOTTOMPADDING", (0,0), (-1,-1), 7),
        ("ROWBACKGROUNDS", (0,1), (-1,-1), [colors.white, colors.HexColor("#f8fafc")]),
    ]))
    story += [forecast_table, Spacer(1, 10),
              Paragraph(f"Historical annual trend: approximately {annual_trend:,} tons per year.", body_style),
              Paragraph("This report was generated automatically from the active dataset in the E-Plastic Dashboard. Upload a new CSV and generate the report again to reflect the new values.", body_style)]

    doc.build(story)
    pdf_buffer.seek(0)
    return send_file(pdf_buffer, mimetype="application/pdf", as_attachment=True,
                     download_name="e_plastic_analysis_report.pdf")



@app.route("/download/state-analysis-report")
@login_required
def download_state_analysis_report():
    """Download a PDF containing the selected state/year analysis and records."""
    state = request.args.get("state", "").strip()
    year_raw = request.args.get("year", "").strip()
    try:
        year = int(year_raw)
    except (TypeError, ValueError):
        flash("Select a state and year, then submit the analysis before downloading its PDF.", "error")
        return redirect(url_for("state_analysis"))

    rows, path = read_dataset()
    matches = [row for row in rows
               if str(row.get("State", "")).strip() == state
               and number(row, "Year") == year]
    if not state or not matches:
        flash("No analysis results were found for that state and year. Please submit the filters first.", "error")
        return redirect(url_for("state_analysis"))

    totals = {}
    for key in matches[0].keys():
        if key in {"State", "Year", "Country"}:
            continue
        values = []
        for row in matches:
            try:
                values.append(float(str(row.get(key, "")).replace(",", "")))
            except (TypeError, ValueError):
                pass
        if values:
            totals[key] = round(sum(values), 2)

    pdf_buffer = BytesIO()
    doc = SimpleDocTemplate(pdf_buffer, pagesize=A4, rightMargin=16*mm, leftMargin=16*mm,
                            topMargin=16*mm, bottomMargin=16*mm,
                            title=f"{state} {year} E-Plastic Waste Analysis", author="E-Plastic Dashboard")
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle("StateReportTitle", parent=styles["Title"], fontSize=20, leading=25,
                                 alignment=TA_CENTER, textColor=colors.HexColor("#1d4ed8"), spaceAfter=8)
    subtitle_style = ParagraphStyle("StateReportSubtitle", parent=styles["Normal"], fontSize=10,
                                   alignment=TA_CENTER, textColor=colors.HexColor("#64748b"), spaceAfter=16)
    section_style = ParagraphStyle("StateReportSection", parent=styles["Heading2"], fontSize=13,
                                   textColor=colors.HexColor("#0f766e"), spaceBefore=10, spaceAfter=7)
    story = [Paragraph("STATE-WISE E-PLASTIC WASTE ANALYSIS", title_style),
             Paragraph(f"State: {state} &nbsp;&nbsp; | &nbsp;&nbsp; Year: {year}", subtitle_style),
             Paragraph("Summary metrics", section_style)]

    summary_data = [["Metric", "Total"]]
    summary_data.extend([[key.replace("_", " "), f"{value:,.2f}"] for key, value in totals.items()])
    if len(summary_data) == 1:
        summary_data.append(["No numeric metrics available", "—"])
    summary_table = Table(summary_data, colWidths=[100*mm, 55*mm], repeatRows=1)
    summary_table.setStyle(TableStyle([
        ("BACKGROUND", (0,0), (-1,0), colors.HexColor("#1d4ed8")),
        ("TEXTCOLOR", (0,0), (-1,0), colors.white),
        ("FONTNAME", (0,0), (-1,0), "Helvetica-Bold"),
        ("GRID", (0,0), (-1,-1), 0.4, colors.HexColor("#cbd5e1")),
        ("ROWBACKGROUNDS", (0,1), (-1,-1), [colors.white, colors.HexColor("#f8fafc")]),
        ("FONTSIZE", (0,0), (-1,-1), 8), ("VALIGN", (0,0), (-1,-1), "MIDDLE"),
        ("TOPPADDING", (0,0), (-1,-1), 6), ("BOTTOMPADDING", (0,0), (-1,-1), 6),
    ]))
    story.extend([summary_table, Spacer(1, 12), Paragraph("Matching dataset records", section_style)])

    columns = list(matches[0].keys())
    record_data = [[str(column).replace("_", " ") for column in columns]]
    for row in matches:
        record_data.append([str(row.get(column, "")) for column in columns])
    available_width = A4[0] - 32*mm
    col_width = available_width / max(len(columns), 1)
    records_table = Table(record_data, colWidths=[col_width] * len(columns), repeatRows=1)
    records_table.setStyle(TableStyle([
        ("BACKGROUND", (0,0), (-1,0), colors.HexColor("#0f766e")),
        ("TEXTCOLOR", (0,0), (-1,0), colors.white),
        ("FONTNAME", (0,0), (-1,0), "Helvetica-Bold"),
        ("GRID", (0,0), (-1,-1), 0.35, colors.HexColor("#cbd5e1")),
        ("ROWBACKGROUNDS", (0,1), (-1,-1), [colors.white, colors.HexColor("#f8fafc")]),
        ("FONTSIZE", (0,0), (-1,-1), 6.5), ("VALIGN", (0,0), (-1,-1), "MIDDLE"),
        ("TOPPADDING", (0,0), (-1,-1), 4), ("BOTTOMPADDING", (0,0), (-1,-1), 4),
    ]))
    story.extend([records_table, Spacer(1, 10),
                  Paragraph(f"Source dataset: {path.name}. This report contains the records and calculated totals for the selected state and year. Charts shown on the website are represented here by their underlying numeric totals.", styles["BodyText"])])
    doc.build(story)
    pdf_buffer.seek(0)
    safe_state = re.sub(r"[^A-Za-z0-9_-]+", "_", state).strip("_") or "state"
    return send_file(pdf_buffer, mimetype="application/pdf", as_attachment=True,
                     download_name=f"{safe_state}_{year}_e_plastic_analysis.pdf")


@app.route("/download/dataset")
@login_required
def download_dataset():
    data_path = active_data_path()
    return send_file(data_path, mimetype="text/csv", as_attachment=True, download_name="e_plastic_uploaded_dataset.csv")


@app.cli.command("create-admin")
def create_admin():
    """Create or promote an administrator account."""
    import getpass
    username = input("Admin username: ").strip()
    password = getpass.getpass("Admin password (min 12 chars): ")
    if not re.fullmatch(r"[A-Za-z0-9_.-]{3,40}", username) or len(password) < 12:
        print("Invalid username or password length.")
        return
    with get_db() as conn:
        row = conn.execute("SELECT id FROM users WHERE username=?", (username,)).fetchone()
        if row:
            conn.execute("UPDATE users SET role='admin', password_hash=? WHERE id=?", (generate_password_hash(password), row["id"]))
        else:
            conn.execute("INSERT INTO users(username,email,password_hash,role) VALUES(?,?,?,'admin')",
                         (username, None, generate_password_hash(password)))
    print(f"Administrator '{username}' is ready.")


if __name__ == "__main__":
    app.run(debug=True)
