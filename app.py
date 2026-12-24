import os
import sqlite3
from datetime import datetime
from functools import wraps

from flask import (
    Flask, render_template, request, redirect, url_for,
    flash, session, g
)
from werkzeug.security import generate_password_hash, check_password_hash

from aws_live import get_live

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
DATABASE = os.path.join(BASE_DIR, "database.db")
app = Flask(__name__)
app.config.update(
    SECRET_KEY=os.environ.get("FLASK_SECRET_KEY", "change-this-local-development-secret"),
)

SAMPLE_ROWS = [
    ("2026-01-01", "EC2", "us-east-1", "Development", 10000, 45),
    ("2026-01-01", "S3", "ap-south-1", "Production", 5000, 80),
    ("2026-01-01", "DynamoDB", "ap-southeast-1", "Testing", 6000, 60),
    ("2026-01-01", "EC2", "us-east-1", "Production", 10000, 40),
    ("2026-02-01", "S3", "ap-south-1", "Development", 5000, 85),
    ("2026-02-01", "DynamoDB", "ap-southeast-1", "Testing", 7000, 65),
    ("2026-02-01", "EC2", "us-east-1", "Development", 12000, 45),
    ("2026-02-01", "S3", "ap-south-1", "Production", 5000, 80),
]


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DATABASE)
        g.db.row_factory = sqlite3.Row
    return g.db


@app.teardown_appcontext
def close_db(_error=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    db = sqlite3.connect(DATABASE)
    db.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            email TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL
        )
    """)
    db.execute("""
        CREATE TABLE IF NOT EXISTS cloud_data (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            date TEXT NOT NULL,
            service TEXT NOT NULL,
            region TEXT NOT NULL,
            tag TEXT NOT NULL,
            cost REAL NOT NULL,
            utilization REAL NOT NULL,
            FOREIGN KEY(user_id) REFERENCES users(id)
        )
    """)
    db.commit()

    email = "admin@example.com"
    row = db.execute("SELECT id FROM users WHERE email = ?", (email,)).fetchone()
    if row is None:
        cur = db.execute(
            "INSERT INTO users (email, password_hash) VALUES (?, ?)",
            (email, generate_password_hash("admin123"))
        )
        user_id = cur.lastrowid
        db.executemany("""
            INSERT INTO cloud_data
            (user_id, date, service, region, tag, cost, utilization)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, [(user_id, *r) for r in SAMPLE_ROWS])
    else:
        user_id = row[0]
        count = db.execute(
            "SELECT COUNT(*) FROM cloud_data WHERE user_id = ?", (user_id,)
        ).fetchone()[0]
        if count == 0:
            db.executemany("""
                INSERT INTO cloud_data
                (user_id, date, service, region, tag, cost, utilization)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, [(user_id, *r) for r in SAMPLE_ROWS])
    db.commit()
    db.close()


# Run at import time so "flask run" also creates the tables.
init_db()


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if "user_id" not in session:
            return redirect(url_for("login"))
        return view(*args, **kwargs)
    return wrapped


def money(value):
    return f"₹{value:,.2f}"


def build_dashboard(user_id):
    db = get_db()
    records = db.execute("""
        SELECT date, service, region, tag, cost, utilization
        FROM cloud_data WHERE user_id = ? ORDER BY date
    """, (user_id,)).fetchall()

    if not records:
        return {
            "has_data": False, "total_cost": 0, "potential_savings": 0,
            "avg_utilization": 0, "service_count": 0, "record_count": 0,
            "service_rows": [], "region_rows": [], "tag_rows": [],
            "monthly_rows": [], "util_rows": [], "recommendations": [],
            "month_labels": [], "month_values": [], "service_max": 1,
            "util_max": 100, "region_gradient": "conic-gradient(#dfe4df 0% 100%)",
            "money": money,
        }

    total_cost = sum(r["cost"] for r in records)
    avg_util = sum(r["utilization"] for r in records) / len(records)

    def aggregate(key):
        result = {}
        for r in records:
            result.setdefault(r[key], {"cost": 0.0, "util": 0.0, "count": 0})
            result[r[key]]["cost"] += r["cost"]
            result[r[key]]["util"] += r["utilization"]
            result[r[key]]["count"] += 1
        return result

    services = aggregate("service")
    regions = aggregate("region")
    tags = aggregate("tag")
    months = {}
    for r in records:
        month_key = r["date"][:7]
        months[month_key] = months.get(month_key, 0) + r["cost"]

    # "or 1" avoids dividing by zero when every cost is 0.
    max_service_cost = max(v["cost"] for v in services.values()) or 1

    service_rows = [
        {"name": k, "cost": v["cost"], "avg_util": v["util"] / v["count"],
         "width": (v["cost"] / max_service_cost) * 100}
        for k, v in sorted(services.items(), key=lambda item: item[1]["cost"], reverse=True)
    ]
    region_rows = [
        {"name": k, "cost": v["cost"], "percent": (v["cost"] / total_cost * 100 if total_cost else 0)}
        for k, v in sorted(regions.items(), key=lambda item: item[1]["cost"], reverse=True)
    ]
    tag_rows = [
        {"name": k, "cost": v["cost"]}
        for k, v in sorted(tags.items(), key=lambda item: item[1]["cost"], reverse=True)
    ]
    monthly_rows = [
        {"month": datetime.strptime(k, "%Y-%m").strftime("%b %Y"), "cost": v}
        for k, v in sorted(months.items())
    ]
    util_rows = [
        {"name": k, "util": v["util"] / v["count"]}
        for k, v in sorted(services.items(), key=lambda item: item[1]["util"] / item[1]["count"])
    ]

    # This is only a heuristic estimate, not a cloud-provider verified saving.
    low_util = [r for r in service_rows if r["avg_util"] < 50]
    estimated_savings = sum(r["cost"] for r in low_util) * 0.20
    recommendations = []
    for item in low_util:
        recommendations.append({
            "title": f"Review {item['name']} utilization",
            "detail": f"Average reported utilization is {item['avg_util']:.1f}%. Check whether the service is oversized or idle before changing it."
        })
    if not recommendations:
        recommendations.append({
            "title": "Continue monitoring utilization",
            "detail": "No service is below the prototype's 50% utilization review threshold in this dataset."
        })

    # SVG chart coordinates; labels are displayed separately for readability.
    values = [r["cost"] for r in monthly_rows]
    max_value = max(values) or 1
    # x runs from 10 to 610, matching the grid lines; a single month is centred.
    points = " ".join(
        f"{(10 + i / (len(values)-1) * 600) if len(values) > 1 else 310:.1f},{110 - (v/max_value)*90:.1f}"
        for i, v in enumerate(values)
    )

    # Build a muted region donut using CSS conic-gradient.
    palette = ["#788B7A", "#A8B0AA", "#C8CEC8", "#9AA6A0", "#687B70", "#D5DAD5"]
    start = 0.0
    stops = []
    for i, region in enumerate(region_rows):
        end = start + region["percent"]
        stops.append(f"{palette[i % len(palette)]} {start:.2f}% {end:.2f}%")
        start = end
    gradient = "conic-gradient(" + ", ".join(stops) + ")" if stops else "conic-gradient(#dfe4df 0% 100%)"

    return {
        "has_data": True,
        "total_cost": total_cost,
        "potential_savings": estimated_savings,
        "avg_utilization": avg_util,
        "service_count": len(services),
        "record_count": len(records),
        "service_rows": service_rows,
        "region_rows": region_rows,
        "tag_rows": tag_rows,
        "monthly_rows": monthly_rows,
        "util_rows": util_rows,
        "recommendations": recommendations,
        "month_labels": [r["month"] for r in monthly_rows],
        "month_values": [r["cost"] for r in monthly_rows],
        "chart_points": points,
        "service_max": max((r["cost"] for r in service_rows), default=1) or 1,
        "util_max": 100,
        "region_gradient": gradient,
        "money": money,
    }


@app.route("/")
def index():
    if "user_id" in session:
        return redirect(url_for("dashboard"))
    return redirect(url_for("login"))


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        user = get_db().execute(
            "SELECT id, email, password_hash FROM users WHERE email = ?", (email,)
        ).fetchone()
        if user and check_password_hash(user["password_hash"], password):
            session.clear()
            session["user_id"] = user["id"]
            session["email"] = user["email"]
            return redirect(url_for("dashboard"))
        flash("Incorrect email or password. Please try again.", "error")
    return render_template("login.html")


@app.route("/dashboard")
@login_required
def dashboard():
    data = build_dashboard(session["user_id"])
    return render_template("dashboard.html", data=data, email=session.get("email"))


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


@app.route("/api/live")
@login_required
def api_live():
    return get_live()


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=True)
