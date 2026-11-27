import os
import sqlite3
from werkzeug.security import generate_password_hash

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_DIR = os.path.join(BASE_DIR, "database")
DB_PATH = os.path.join(DB_DIR, "bus_alert.db")


def get_db():
    """Open a SQLite connection and return rows like dictionaries."""
    os.makedirs(DB_DIR, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    """Create all tables. Safe to run every time the app starts."""
    conn = get_db()
    conn.executescript("""
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT NOT NULL UNIQUE,
        email TEXT NOT NULL UNIQUE,
        password_hash TEXT NOT NULL,
        role TEXT NOT NULL CHECK(role IN ('admin','faculty','student','driver')),
        phone TEXT,
        status TEXT NOT NULL DEFAULT 'active'
            CHECK(status IN ('active','inactive'))
    );

    CREATE TABLE IF NOT EXISTS bus_routes (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        bus_number TEXT NOT NULL,
        route_name TEXT NOT NULL,
        departure_time TEXT,
        status TEXT NOT NULL DEFAULT 'active'
            CHECK(status IN ('active','inactive'))
    );

    CREATE TABLE IF NOT EXISTS students (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL UNIQUE,
        register_number TEXT NOT NULL UNIQUE,
        department TEXT NOT NULL,
        bus_route_id INTEGER,
        language TEXT NOT NULL DEFAULT 'en' CHECK(language IN ('en','ta')),
        FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE,
        FOREIGN KEY(bus_route_id) REFERENCES bus_routes(id) ON DELETE SET NULL
    );

    CREATE TABLE IF NOT EXISTS drivers (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL UNIQUE,
        bus_route_id INTEGER NOT NULL,
        tracking_active INTEGER NOT NULL DEFAULT 0,
        tracking_started_at TEXT,
        FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE,
        FOREIGN KEY(bus_route_id) REFERENCES bus_routes(id) ON DELETE RESTRICT
    );

    CREATE TABLE IF NOT EXISTS bus_locations (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        driver_id INTEGER NOT NULL,
        bus_route_id INTEGER NOT NULL,
        latitude REAL NOT NULL,
        longitude REAL NOT NULL,
        accuracy REAL,
        recorded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY(driver_id) REFERENCES drivers(id) ON DELETE CASCADE,
        FOREIGN KEY(bus_route_id) REFERENCES bus_routes(id) ON DELETE CASCADE
    );
    CREATE INDEX IF NOT EXISTS idx_bus_locations_route_time ON bus_locations(bus_route_id, id);

    CREATE TABLE IF NOT EXISTS faculty (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL UNIQUE,
        department TEXT,
        FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
    );

    CREATE TABLE IF NOT EXISTS alerts (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        title TEXT NOT NULL,
        alert_type TEXT NOT NULL,
        description TEXT NOT NULL,
        affected_date TEXT NOT NULL,
        route_id INTEGER,
        created_by INTEGER NOT NULL,
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY(route_id) REFERENCES bus_routes(id) ON DELETE SET NULL,
        FOREIGN KEY(created_by) REFERENCES users(id)
    );

    CREATE TABLE IF NOT EXISTS notifications (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        alert_id INTEGER NOT NULL,
        student_id INTEGER NOT NULL,
        phone_number TEXT,
        delivery_status TEXT NOT NULL DEFAULT 'pending',
        provider_message_id TEXT,
        error_message TEXT,
        sent_at TEXT,
        UNIQUE(alert_id, student_id),
        FOREIGN KEY(alert_id) REFERENCES alerts(id) ON DELETE CASCADE,
        FOREIGN KEY(student_id) REFERENCES students(id) ON DELETE CASCADE
    );
    """)
    # Migrate older user tables whose role CHECK constraint did not include drivers.
    user_sql = conn.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='users'").fetchone()[0]
    if "'driver'" not in user_sql:
        conn.execute("PRAGMA foreign_keys=OFF")
        conn.executescript("""
        CREATE TABLE users_new (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL UNIQUE,
            email TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL,
            role TEXT NOT NULL CHECK(role IN ('admin','faculty','student','driver')),
            phone TEXT,
            status TEXT NOT NULL DEFAULT 'active' CHECK(status IN ('active','inactive'))
        );
        INSERT INTO users_new(id,username,email,password_hash,role,phone,status)
            SELECT id,username,email,password_hash,role,phone,status FROM users;
        DROP TABLE users;
        ALTER TABLE users_new RENAME TO users;
        """)
        conn.execute("PRAGMA foreign_keys=ON")

    # Add student language preference to databases created by older versions.
    student_columns = {row[1] for row in conn.execute("PRAGMA table_info(students)").fetchall()}
    if "language" not in student_columns:
        conn.execute("ALTER TABLE students ADD COLUMN language TEXT NOT NULL DEFAULT 'en'")

    # Safe migration for projects created before alternative-bus support.
    alert_columns = {row[1] for row in conn.execute("PRAGMA table_info(alerts)").fetchall()}
    if "alternative_route_id" not in alert_columns:
        conn.execute("ALTER TABLE alerts ADD COLUMN alternative_route_id INTEGER REFERENCES bus_routes(id) ON DELETE SET NULL")

    # Create a first-run admin only when no admin exists.
    admin = conn.execute("SELECT id FROM users WHERE role='admin' LIMIT 1").fetchone()
    if not admin:
        conn.execute(
            """INSERT INTO users(username,email,password_hash,role,status)
               VALUES(?,?,?,?,?)""",
            ("admin", "admin@gojan.edu", generate_password_hash("Admin@123"), "admin", "active")
        )
    conn.commit()
    conn.close()
