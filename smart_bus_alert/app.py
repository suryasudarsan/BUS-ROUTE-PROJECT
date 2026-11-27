import os
from datetime import datetime
from urllib.parse import quote
from functools import wraps

from dotenv import load_dotenv
from flask import Flask, render_template, render_template_string, request, redirect, url_for, flash, session, jsonify
from flask_wtf.csrf import CSRFProtect
from werkzeug.security import check_password_hash, generate_password_hash

from database import get_db, init_db
from whatsapp import send_whatsapp_text

load_dotenv()
app = Flask(__name__)
app.config["SECRET_KEY"] = os.getenv("SECRET_KEY", "dev-only-change-this-secret")
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["SESSION_COOKIE_SECURE"] = os.getenv("HTTPS_ONLY", "0") == "1"
CSRFProtect(app)


def role_required(*roles):
    """Protect a page so only signed-in users with the listed role can open it."""
    def decorator(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            if not session.get("user_id"):
                return redirect(url_for("login"))
            if session.get("role") not in roles:
                flash("You do not have permission to open that page.", "error")
                return redirect(url_for("dashboard"))
            return view(*args, **kwargs)
        return wrapped
    return decorator


def current_user():
    if not session.get("user_id"):
        return None
    conn = get_db()
    user = conn.execute(
        "SELECT id, username, email, role, phone, status FROM users WHERE id=?",
        (session["user_id"],)
    ).fetchone()
    conn.close()
    return user


@app.context_processor
def inject_user():
    return {"current_user": current_user()}


@app.route("/", methods=["GET", "POST"])
def login():
    if session.get("user_id"):
        return redirect(url_for("dashboard"))
    if request.method == "POST":
        identity = request.form.get("identity", "").strip()
        password = request.form.get("password", "")
        conn = get_db()
        user = conn.execute(
            """SELECT * FROM users
               WHERE (username=? OR email=?) AND status='active'""",
            (identity, identity)
        ).fetchone()
        conn.close()

        if user and check_password_hash(user["password_hash"], password):
            session.clear()
            session["user_id"] = user["id"]
            session["role"] = user["role"]
            session["username"] = user["username"]
            return redirect(url_for("dashboard"))
        flash("Invalid login details or inactive account.", "error")
    return render_template("login.html")


@app.route("/dashboard")
def dashboard():
    if not session.get("user_id"):
        return redirect(url_for("login"))
    role = session.get("role")
    if role == "admin":
        return redirect(url_for("admin_dashboard"))
    if role == "faculty":
        return redirect(url_for("faculty_dashboard"))
    if role == "driver":
        return redirect(url_for("driver_dashboard"))
    if role == "student":
        return redirect(url_for("student_dashboard"))
    session.clear()
    return redirect(url_for("login"))


@app.route("/logout", methods=["POST"])
def logout():
    session.clear()
    flash("You have been logged out.", "success")
    return redirect(url_for("login"))


@app.route("/admin", methods=["GET", "POST"])
@role_required("admin")
def admin_dashboard():
    conn = get_db()

    if request.method == "POST":
        action = request.form.get("action")

        if action == "create_user":
            username = request.form.get("username", "").strip()
            email = request.form.get("email", "").strip().lower()
            password = request.form.get("password", "")
            role = request.form.get("role", "")
            phone = request.form.get("phone", "").strip()
            if not username or not email or len(password) < 8 or role not in ("faculty", "student", "driver"):
                flash("Enter all required details. Password must be at least 8 characters.", "error")
            else:
                try:
                    cur = conn.execute(
                        """INSERT INTO users(username,email,password_hash,role,phone)
                           VALUES(?,?,?,?,?)""",
                        (username, email, generate_password_hash(password), role, phone)
                    )
                    user_id = cur.lastrowid
                    if role == "student":
                        reg = request.form.get("register_number", "").strip()
                        dept = request.form.get("department", "").strip()
                        route = request.form.get("bus_route_id") or None
                        if not reg or not dept:
                            raise ValueError("Register number and department are required for students.")
                        conn.execute(
                            """INSERT INTO students(user_id,register_number,department,bus_route_id)
                               VALUES(?,?,?,?)""", (user_id, reg, dept, route)
                        )
                    elif role == "driver":
                        route = request.form.get("driver_route_id") or None
                        if not route:
                            raise ValueError("Select the bus route assigned to this driver.")
                        conn.execute("INSERT INTO drivers(user_id,bus_route_id) VALUES(?,?)", (user_id, route))
                    else:
                        dept = request.form.get("department_faculty", "").strip()
                        conn.execute("INSERT INTO faculty(user_id,department) VALUES(?,?)", (user_id, dept))
                    conn.commit()
                    flash(f"{role.title()} account created successfully.", "success")
                except (ValueError, Exception) as exc:
                    conn.rollback()
                    flash(f"Could not create account: {exc}", "error")

        elif action == "create_route":
            bus = request.form.get("bus_number", "").strip()
            name = request.form.get("route_name", "").strip()
            departure = request.form.get("departure_time", "").strip()
            if bus and name:
                conn.execute(
                    "INSERT INTO bus_routes(bus_number,route_name,departure_time) VALUES(?,?,?)",
                    (bus, name, departure)
                )
                conn.commit()
                flash("Bus route added.", "success")
            else:
                flash("Bus number and route name are required.", "error")

        elif action == "assign_route":
            user_id = request.form.get("user_id")
            route_id = request.form.get("route_id") or None
            target = conn.execute("SELECT role FROM users WHERE id=?", (user_id,)).fetchone()
            if target and target["role"] == "student":
                conn.execute("UPDATE students SET bus_route_id=? WHERE user_id=?", (route_id, user_id))
            elif target and target["role"] == "driver" and route_id:
                conn.execute("UPDATE drivers SET bus_route_id=? WHERE user_id=?", (route_id, user_id))
            conn.commit()
            flash("Bus route assignment updated.", "success")

        elif action == "toggle_user":
            user_id = request.form.get("user_id", type=int)
            target = conn.execute("SELECT status, role FROM users WHERE id=?", (user_id,)).fetchone()
            if target and target["role"] != "admin" and user_id != session.get("user_id"):
                new_status = "inactive" if target["status"] == "active" else "active"
                conn.execute("UPDATE users SET status=? WHERE id=?", (new_status, user_id))
                conn.commit()
                flash("Account status updated.", "success")
            else:
                flash("This account cannot be changed.", "error")

        elif action == "reset_password":
            user_id = request.form.get("user_id", type=int)
            new_password = request.form.get("new_password", "")
            target = conn.execute("SELECT role FROM users WHERE id=?", (user_id,)).fetchone()
            if not target or target["role"] == "admin" or user_id == session.get("user_id"):
                flash("This account cannot be changed.", "error")
            elif len(new_password) < 8:
                flash("New password must be at least 8 characters.", "error")
            else:
                conn.execute(
                    "UPDATE users SET password_hash=? WHERE id=?",
                    (generate_password_hash(new_password), user_id)
                )
                conn.commit()
                flash("Password reset successfully. Share the new password securely with that user.", "success")

        elif action == "delete_user":
            user_id = request.form.get("user_id", type=int)
            target = conn.execute("SELECT id, role, username FROM users WHERE id=?", (user_id,)).fetchone()
            if not target or target["role"] == "admin" or user_id == session.get("user_id"):
                flash("This account cannot be deleted.", "error")
            else:
                try:
                    # Remove dependent records first so deletion works with foreign keys enabled.
                    student = conn.execute("SELECT id FROM students WHERE user_id=?", (user_id,)).fetchone()
                    driver = conn.execute("SELECT id FROM drivers WHERE user_id=?", (user_id,)).fetchone()
                    created_alerts = conn.execute("SELECT id FROM alerts WHERE created_by=?", (user_id,)).fetchall()
                    for alert in created_alerts:
                        conn.execute("DELETE FROM notifications WHERE alert_id=?", (alert["id"],))
                    conn.execute("DELETE FROM alerts WHERE created_by=?", (user_id,))
                    if student:
                        conn.execute("DELETE FROM notifications WHERE student_id=?", (student["id"],))
                        conn.execute("DELETE FROM students WHERE user_id=?", (user_id,))
                    if driver:
                        conn.execute("DELETE FROM bus_locations WHERE driver_id=?", (driver["id"],))
                        conn.execute("DELETE FROM drivers WHERE user_id=?", (user_id,))
                    conn.execute("DELETE FROM faculty WHERE user_id=?", (user_id,))
                    conn.execute("DELETE FROM users WHERE id=? AND role!='admin'", (user_id,))
                    conn.commit()
                    flash(f"User account '{target['username']}' deleted.", "success")
                except Exception as exc:
                    conn.rollback()
                    flash(f"Could not delete user: {exc}", "error")

        elif action == "delete_route":
            conn.execute("DELETE FROM bus_routes WHERE id=?", (request.form.get("route_id"),))
            conn.commit()
            flash("Route deleted. Students assigned to it are now unassigned.", "success")

    stats = {
        "students": conn.execute("SELECT COUNT(*) FROM users WHERE role='student'").fetchone()[0],
        "faculty": conn.execute("SELECT COUNT(*) FROM users WHERE role='faculty'").fetchone()[0],
        "routes": conn.execute("SELECT COUNT(*) FROM bus_routes").fetchone()[0],
        "alerts": conn.execute("SELECT COUNT(*) FROM alerts").fetchone()[0],
        "buses": conn.execute("SELECT COUNT(DISTINCT bus_number) FROM bus_routes").fetchone()[0],
        "drivers": conn.execute("SELECT COUNT(*) FROM users WHERE role='driver'").fetchone()[0]
    }
    users = conn.execute("""
        SELECT u.id,u.username,u.email,u.role,u.phone,u.status,
               s.id AS student_id,s.register_number,s.department,s.bus_route_id,
               f.department AS faculty_department,d.id AS driver_id,d.bus_route_id AS driver_route_id
        FROM users u
        LEFT JOIN students s ON s.user_id=u.id
        LEFT JOIN faculty f ON f.user_id=u.id
        LEFT JOIN drivers d ON d.user_id=u.id
        ORDER BY u.id DESC
    """).fetchall()
    routes = conn.execute("SELECT * FROM bus_routes ORDER BY id DESC").fetchall()
    alerts = conn.execute("""
        SELECT a.*,u.username,r.bus_number,r.route_name
        FROM alerts a JOIN users u ON u.id=a.created_by
        LEFT JOIN bus_routes r ON r.id=a.route_id
        ORDER BY a.id DESC LIMIT 30
    """).fetchall()
    conn.close()
    return render_template("admin_dashboard.html", stats=stats, users=users, routes=routes, alerts=alerts)


@app.route("/faculty", methods=["GET", "POST"])
@role_required("faculty")
def faculty_dashboard():
    conn = get_db()
    if request.method == "POST":
        title = request.form.get("title", "").strip()
        alert_type = request.form.get("alert_type", "")
        description = request.form.get("description", "").strip()
        affected_date = request.form.get("affected_date", "")
        route_id = request.form.get("route_id") or None
        alternative_route_id = request.form.get("alternative_route_id") or None

        if not title or not description or not affected_date or alert_type not in (
            "Bus Cancellation", "Route Change", "College Holiday", "Examination", "Special Announcement"
        ):
            flash("Please complete all alert fields.", "error")
        else:
            cur = conn.execute(
                """INSERT INTO alerts(title,alert_type,description,affected_date,route_id,created_by,alternative_route_id)
                   VALUES(?,?,?,?,?,?,?)""",
                (title, alert_type, description, affected_date, route_id, session["user_id"], alternative_route_id)
            )
            alert_id = cur.lastrowid
            if route_id:
                students = conn.execute("""
                    SELECT s.id AS student_id,u.phone
                    FROM students s JOIN users u ON u.id=s.user_id
                    WHERE s.bus_route_id=? AND u.status='active'
                """, (route_id,)).fetchall()
            else:
                students = conn.execute("""
                    SELECT s.id AS student_id,u.phone
                    FROM students s JOIN users u ON u.id=s.user_id
                    WHERE u.status='active'
                """).fetchall()

            route = conn.execute("SELECT bus_number,route_name FROM bus_routes WHERE id=?", (route_id,)).fetchone() if route_id else None
            alternative_route = conn.execute("SELECT bus_number,route_name FROM bus_routes WHERE id=?", (alternative_route_id,)).fetchone() if alternative_route_id else None
            route_text = f"{route['route_name']} (Bus {route['bus_number']})" if route else "All routes"
            bus_text = f"Bus {route['bus_number']}" if route else "All buses"
            alternative_text = f"Bus {alternative_route['bus_number']} – {alternative_route['route_name']}" if alternative_route else "Not specified"
            message = (
                "GOJAN COLLEGE – BUS ALERT\n\n"
                f"{title}\nStatus / Type: {alert_type}\n"
                f"Bus Number: {bus_text}\nRoute: {route_text}\n"
                f"Date: {affected_date}\nAlternative Bus: {alternative_text}\n\n"
                f"Reason / Details: {description}\n\n"
                "Regards,\nGOJAN College Transportation Department"
            )

            results = []
            for student in students:
                conn.execute(
                    """INSERT OR IGNORE INTO notifications
                       (alert_id,student_id,phone_number,delivery_status)
                       VALUES(?,?,?,'pending')""",
                    (alert_id, student["student_id"], student["phone"])
                )
                result = send_whatsapp_text(student["phone"], message)
                status = "sent" if result["success"] else "failed"
                conn.execute(
                    """UPDATE notifications
                       SET delivery_status=?,provider_message_id=?,error_message=?,
                           sent_at=CASE WHEN ?='sent' THEN CURRENT_TIMESTAMP ELSE NULL END
                       WHERE alert_id=? AND student_id=?""",
                    (status, result["message_id"], result["error"], status, alert_id, student["student_id"])
                )
                results.append(result)

            conn.commit()
            sent = sum(1 for r in results if r["success"])
            failed = len(results) - sent
            if not students:
                flash("Alert published. No active students were assigned to the selected audience.", "success")
            else:
                flash(f"Alert published. WhatsApp accepted: {sent}; failed/not sent: {failed}. Check status below.", "success")
    routes = conn.execute("SELECT * FROM bus_routes WHERE status='active' ORDER BY route_name").fetchall()
    alerts = conn.execute("""
        SELECT a.*,r.bus_number,r.route_name,ar.bus_number AS alternative_bus_number,ar.route_name AS alternative_route_name,
               COUNT(n.id) AS notification_count,
               SUM(CASE WHEN n.delivery_status='sent' THEN 1 ELSE 0 END) AS sent_count,
               SUM(CASE WHEN n.delivery_status='failed' THEN 1 ELSE 0 END) AS failed_count
        FROM alerts a LEFT JOIN bus_routes r ON r.id=a.route_id
        LEFT JOIN bus_routes ar ON ar.id=a.alternative_route_id
        LEFT JOIN notifications n ON n.alert_id=a.id
        WHERE a.created_by=?
        GROUP BY a.id ORDER BY a.id DESC
    """, (session["user_id"],)).fetchall()
    conn.close()
    return render_template("faculty_dashboard.html", routes=routes, alerts=alerts)


@app.route("/driver")
@role_required("driver")
def driver_dashboard():
    conn = get_db()
    driver = conn.execute("""
        SELECT d.id AS driver_id,d.bus_route_id,d.tracking_active,u.username,
               r.bus_number,r.route_name
        FROM drivers d JOIN users u ON u.id=d.user_id
        JOIN bus_routes r ON r.id=d.bus_route_id WHERE d.user_id=?
    """, (session["user_id"],)).fetchone()
    conn.close()
    if not driver:
        flash("No bus is assigned to this driver. Contact the administrator.", "error")
        return redirect(url_for("logout"))
    return render_template("driver_dashboard.html", driver=driver)


@app.route("/api/driver/tracking/start", methods=["POST"])
@role_required("driver")
def start_tracking():
    conn = get_db()
    cur = conn.execute("UPDATE drivers SET tracking_active=1,tracking_started_at=CURRENT_TIMESTAMP WHERE user_id=?", (session["user_id"],))
    conn.commit(); conn.close()
    if not cur.rowcount:
        return jsonify(ok=False, error="Driver profile not found"), 404
    return jsonify(ok=True, message="Live tracking started")


@app.route("/api/driver/tracking/stop", methods=["POST"])
@role_required("driver")
def stop_tracking():
    conn = get_db()
    conn.execute("UPDATE drivers SET tracking_active=0 WHERE user_id=?", (session["user_id"],))
    conn.commit(); conn.close()
    return jsonify(ok=True, message="Live tracking stopped")


@app.route("/api/driver/location", methods=["POST"])
@role_required("driver")
def update_driver_location():
    data = request.get_json(silent=True) or {}
    try:
        lat, lon = float(data.get("latitude")), float(data.get("longitude"))
        accuracy = float(data.get("accuracy")) if data.get("accuracy") is not None else None
        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            raise ValueError()
    except (TypeError, ValueError):
        return jsonify(ok=False, error="Invalid GPS coordinates"), 400
    conn = get_db()
    driver = conn.execute("SELECT id,bus_route_id,tracking_active FROM drivers WHERE user_id=?", (session["user_id"],)).fetchone()
    if not driver or not driver["tracking_active"]:
        conn.close(); return jsonify(ok=False, error="Tracking is not active"), 409
    conn.execute("INSERT INTO bus_locations(driver_id,bus_route_id,latitude,longitude,accuracy) VALUES(?,?,?,?,?)",
                 (driver["id"],driver["bus_route_id"],lat,lon,accuracy))
    conn.commit(); conn.close()
    return jsonify(ok=True)


@app.route("/api/bus/live-locations")
@role_required("admin", "faculty", "student")
def live_bus_locations():
    conn = get_db()
    rows = conn.execute("""
        SELECT d.id AS driver_id,r.id AS route_id,r.bus_number,r.route_name,
               u.username AS driver_name, bl.latitude,bl.longitude,bl.accuracy,bl.recorded_at
        FROM drivers d JOIN users u ON u.id=d.user_id
        JOIN bus_routes r ON r.id=d.bus_route_id
        JOIN bus_locations bl ON bl.id=(SELECT MAX(x.id) FROM bus_locations x WHERE x.driver_id=d.id)
        WHERE d.tracking_active=1 AND u.status='active'
        ORDER BY r.bus_number
    """).fetchall()
    paths = {}
    for row in rows:
        path = conn.execute("SELECT latitude,longitude FROM bus_locations WHERE driver_id=? ORDER BY id DESC LIMIT 100", (row["driver_id"],)).fetchall()
        paths[str(row["route_id"])] = [[pt["latitude"],pt["longitude"]] for pt in reversed(path)]
    conn.close()
    return jsonify(buses=[{**dict(row), "path": paths.get(str(row["route_id"]), [])} for row in rows])


@app.route("/whatsapp/share/<int:alert_id>")
@role_required("faculty", "admin")
def whatsapp_share(alert_id):
    """Open WhatsApp with this saved alert pre-filled; user chooses recipient/group and sends."""
    conn = get_db()
    alert = conn.execute("""
        SELECT a.*,r.bus_number,r.route_name,
               ar.bus_number AS alternative_bus_number,ar.route_name AS alternative_route_name
        FROM alerts a
        LEFT JOIN bus_routes r ON r.id=a.route_id
        LEFT JOIN bus_routes ar ON ar.id=a.alternative_route_id
        WHERE a.id=?
    """, (alert_id,)).fetchone()
    conn.close()
    if not alert:
        flash("Alert not found.", "error")
        return redirect(url_for("dashboard"))

    # Faculty may share only alerts they created; admins can share any alert.
    if session.get("role") == "faculty" and alert["created_by"] != session.get("user_id"):
        flash("You can share only your own alerts.", "error")
        return redirect(url_for("faculty_dashboard"))

    bus_text = f"Bus {alert['bus_number']}" if alert["bus_number"] else "All buses"
    route_text = alert["route_name"] or "All routes"
    alternative_text = (
        f"Bus {alert['alternative_bus_number']} – {alert['alternative_route_name']}"
        if alert["alternative_bus_number"] else "Not specified"
    )
    message = (
        "GOJAN COLLEGE – BUS ALERT\n\n"
        f"{alert['title']}\n"
        f"Status / Type: {alert['alert_type']}\n"
        f"Bus Number: {bus_text}\n"
        f"Route: {route_text}\n"
        f"Date: {alert['affected_date']}\n"
        f"Alternative Bus: {alternative_text}\n\n"
        f"Reason / Details: {alert['description']}\n\n"
        "Regards,\nGOJAN College Transportation Department"
    )
    encoded_message = quote(message, safe="")
    desktop_url = "whatsapp://send?text=" + encoded_message
    web_url = "https://web.whatsapp.com/send?text=" + encoded_message
    # Try the installed WhatsApp Desktop app first. Browsers do not expose a
    # reliable API to detect whether the custom-protocol handler is installed,
    # so keep an explicit Web fallback instead of falsely claiming detection.
    return render_template_string('''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Opening WhatsApp</title><style>
body{font-family:Arial,sans-serif;background:#f4f7f6;display:grid;place-items:center;min-height:100vh;margin:0;color:#182522}
.card{background:white;padding:30px;border-radius:16px;max-width:520px;width:calc(100% - 48px);box-shadow:0 8px 30px #0001;text-align:center}
h2{margin-top:0}.btn{display:inline-block;margin:10px 5px;padding:13px 20px;border-radius:9px;text-decoration:none;font-weight:bold}
.primary{background:#25d366;color:#073b20}.secondary{background:#edf1ef;color:#26332e}.hint{color:#60716a;font-size:14px;line-height:1.5}
</style></head><body><main class="card"><h2>Opening WhatsApp Desktop…</h2>
<p>If WhatsApp is installed and logged in on this computer, it should open with your alert message ready.</p>
<a class="btn primary" href="{{ desktop_url }}">Open WhatsApp Desktop</a>
<p class="hint">If the desktop app is not installed or does not open, use WhatsApp Web below.</p>
<a class="btn secondary" href="{{ web_url }}" target="_blank" rel="noopener">Open WhatsApp Web</a>
</main><script>window.location.href = {{ desktop_url|tojson }};</script></body></html>''', desktop_url=desktop_url, web_url=web_url)


@app.route("/student/language", methods=["POST"])
@role_required("student")
def update_student_language():
    language = request.form.get("language", "en")
    if language not in ("en", "ta"):
        flash("Invalid language selection.", "error")
        return redirect(url_for("student_dashboard"))
    conn = get_db()
    conn.execute("UPDATE students SET language=? WHERE user_id=?", (language, session["user_id"]))
    conn.commit()
    conn.close()
    flash("மொழி மாற்றப்பட்டது." if language == "ta" else "Language preference saved.", "success")
    return redirect(url_for("student_dashboard"))


@app.route("/student")
@role_required("student")
def student_dashboard():
    conn = get_db()
    student = conn.execute("""
        SELECT s.*,u.username,u.email,u.phone,r.bus_number,r.route_name,r.departure_time
        FROM students s JOIN users u ON u.id=s.user_id
        LEFT JOIN bus_routes r ON r.id=s.bus_route_id
        WHERE s.user_id=?
    """, (session["user_id"],)).fetchone()
    if not student:
        conn.close()
        flash("Student profile was not found. Contact the administrator.", "error")
        return redirect(url_for("logout"))

    alerts = conn.execute("""
        SELECT a.*,r.bus_number,r.route_name,ar.bus_number AS alternative_bus_number,ar.route_name AS alternative_route_name,n.delivery_status,n.sent_at
        FROM alerts a
        LEFT JOIN bus_routes r ON r.id=a.route_id
        LEFT JOIN bus_routes ar ON ar.id=a.alternative_route_id
        LEFT JOIN notifications n ON n.alert_id=a.id AND n.student_id=?
        WHERE a.route_id IS NULL OR a.route_id=?
        ORDER BY a.id DESC LIMIT 50
    """, (student["id"], student["bus_route_id"])).fetchall()
    conn.close()
    return render_template("student_dashboard.html", student=student, alerts=alerts)


@app.errorhandler(403)
def forbidden(_error):
    return "Access denied.", 403


if __name__ == "__main__":
    init_db()
    app.run(host="0.0.0.0", port=5000, debug=os.getenv("FLASK_DEBUG", "0") == "1")