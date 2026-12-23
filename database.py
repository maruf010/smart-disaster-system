import os
import sqlite3
from config import DB_PATH

def get_connection():
    db_dir = os.path.dirname(DB_PATH)
    if db_dir:
        os.makedirs(db_dir, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_connection()
    cur = conn.cursor()

    cur.executescript("""
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE NOT NULL,
        password TEXT NOT NULL,
        role TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS disasters (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        type TEXT NOT NULL,
        area TEXT NOT NULL,
        severity TEXT NOT NULL,
        affected_people INTEGER DEFAULT 0,
        status TEXT DEFAULT 'ACTIVE',
        created_at TEXT DEFAULT CURRENT_TIMESTAMP
    );

    CREATE TABLE IF NOT EXISTS emergency_requests (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        disaster_id INTEGER,
        requester_name TEXT,
        location TEXT NOT NULL,
        emergency_type TEXT NOT NULL,
        people_affected INTEGER DEFAULT 0,
        injured INTEGER DEFAULT 0,
        children_elderly INTEGER DEFAULT 0,
        life_threat INTEGER DEFAULT 0,
        resource_shortage INTEGER DEFAULT 0,
        priority_score INTEGER DEFAULT 0,
        priority_level TEXT,
        status TEXT DEFAULT 'PENDING',
        created_at TEXT DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY(disaster_id) REFERENCES disasters(id)
    );

    CREATE TABLE IF NOT EXISTS shelters (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        location TEXT NOT NULL,
        capacity INTEGER NOT NULL,
        occupied INTEGER DEFAULT 0,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP
    );

    CREATE TABLE IF NOT EXISTS resources (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        category TEXT NOT NULL,
        quantity REAL DEFAULT 0,
        unit TEXT NOT NULL,
        minimum_stock REAL DEFAULT 0,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP
    );

    CREATE TABLE IF NOT EXISTS rescue_teams (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        specialization TEXT NOT NULL,
        members INTEGER DEFAULT 0,
        current_location TEXT NOT NULL,
        status TEXT DEFAULT 'AVAILABLE',
        created_at TEXT DEFAULT CURRENT_TIMESTAMP
    );

    CREATE TABLE IF NOT EXISTS volunteers (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        skill TEXT NOT NULL,
        location TEXT NOT NULL,
        contact TEXT,
        availability TEXT DEFAULT 'YES',
        created_at TEXT DEFAULT CURRENT_TIMESTAMP
    );

    CREATE TABLE IF NOT EXISTS roads (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        from_location TEXT NOT NULL,
        to_location TEXT NOT NULL,
        distance REAL NOT NULL,
        status TEXT DEFAULT 'OPEN'
    );

    CREATE TABLE IF NOT EXISTS resource_allocations (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        resource_id INTEGER,
        area TEXT NOT NULL,
        population INTEGER NOT NULL,
        allocated_quantity REAL NOT NULL,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY(resource_id) REFERENCES resources(id)
    );
    """)

    # default admin
    cur.execute("SELECT COUNT(*) AS c FROM users")
    if cur.fetchone()["c"] == 0:
        cur.execute(
            "INSERT INTO users (username,password,role) VALUES (?,?,?)",
            ("admin", "admin123", "ADMIN")
        )

    # sample roads
    cur.execute("SELECT COUNT(*) AS c FROM roads")
    if cur.fetchone()["c"] == 0:
        roads = [
            ("A", "B", 4, "OPEN"),
            ("A", "C", 2, "OPEN"),
            ("B", "D", 3, "OPEN"),
            ("C", "D", 2, "OPEN"),
            ("B", "C", 2, "OPEN"),
        ]
        cur.executemany(
            "INSERT INTO roads(from_location,to_location,distance,status) VALUES (?,?,?,?)",
            roads
        )

    # Safe migrations for existing databases
    def ensure_column(table_name, col_name, col_def, fill_timestamp=False):
        cols = [c[1] for c in cur.execute(f"PRAGMA table_info({table_name})").fetchall()]
        if col_name not in cols:
            cur.execute(f"ALTER TABLE {table_name} ADD COLUMN {col_name} {col_def}")
            if fill_timestamp:
                cur.execute(f"UPDATE {table_name} SET {col_name} = CURRENT_TIMESTAMP WHERE {col_name} IS NULL OR {col_name} = ''")

    ensure_column("users", "full_name", "TEXT DEFAULT ''")
    ensure_column("users", "phone", "TEXT DEFAULT ''")
    ensure_column("users", "email", "TEXT DEFAULT ''")
    ensure_column("users", "location", "TEXT DEFAULT ''")
    ensure_column("users", "created_at", "TEXT DEFAULT ''", fill_timestamp=True)
    ensure_column("users", "last_login", "TEXT DEFAULT ''")
    ensure_column("users", "login_count", "INTEGER DEFAULT 0")
    ensure_column("emergency_requests", "user_id", "INTEGER DEFAULT NULL")
    ensure_column("emergency_requests", "created_at", "TEXT DEFAULT ''", fill_timestamp=True)
    ensure_column("disasters", "created_at", "TEXT DEFAULT ''", fill_timestamp=True)
    ensure_column("shelters", "created_at", "TEXT DEFAULT ''", fill_timestamp=True)
    ensure_column("resources", "created_at", "TEXT DEFAULT ''", fill_timestamp=True)
    ensure_column("rescue_teams", "created_at", "TEXT DEFAULT ''", fill_timestamp=True)
    ensure_column("volunteers", "created_at", "TEXT DEFAULT ''", fill_timestamp=True)
    ensure_column("resource_allocations", "created_at", "TEXT DEFAULT ''", fill_timestamp=True)

    conn.commit()

    # Seed rich, realistic location-wise demo data idempotently (survives restarts/redeploys)
    seed_users = [
        ("rafiqul", "user123", "CITIZEN", "Rafiqul Islam", "01711-234561", "rafiqul@sderms.bd", "Mirpur 11, Dhaka", "2026-12-23 19:20:00", 4),
        ("nusrat", "user123", "CITIZEN", "Nusrat Jahan", "01812-345672", "nusrat@sderms.bd", "Chawkbazar, Old Dhaka", "2026-12-23 20:05:00", 3),
        ("tanvir", "user123", "CITIZEN", "Tanvir Ahmed", "01913-456783", "tanvir@sderms.bd", "Uttara Sector 7, Dhaka", "2026-12-23 21:12:00", 2),
        ("farhana", "user123", "CITIZEN", "Farhana Yasmin", "01614-567894", "farhana@sderms.bd", "Rupnagar, Mirpur", "2026-12-23 18:40:00", 2),
        ("rakib", "user123", "CITIZEN", "Rakib Hasan", "01715-678905", "rakib@sderms.bd", "Ashulia, Savar", "2026-12-23 22:15:00", 5),
        ("mehedi", "user123", "CITIZEN", "Mehedi Karim", "01516-789016", "mehedi@sderms.bd", "Dhanmondi 27, Dhaka", "2026-12-23 17:50:00", 1),
        ("vendor_dhaka", "vendor123", "VENDOR", "Karim Relief Suppliers", "01719-888101", "vendor@sderms.bd", "Tejgaon Hub, Dhaka", "2026-12-23 23:10:00", 6),
        ("vol_sylhet", "vol123", "VOLUNTEER", "Sadia Afrin", "01712-100201", "sadia@sderms.bd", "Mirpur 10, Dhaka", "2026-12-23 23:30:00", 7),
    ]
    for uname, pwd, role, fname, phone, email, loc, llogin, lcount in seed_users:
        ex = cur.execute("SELECT id, last_login, location, email FROM users WHERE username = ?", (uname,)).fetchone()
        if not ex:
            cur.execute(
                "INSERT INTO users (username, password, role, full_name, phone, email, location, last_login, login_count) VALUES (?,?,?,?,?,?,?,?,?)",
                (uname, pwd, role, fname, phone, email, loc, llogin, lcount),
            )
        else:
            if not ex["last_login"]:
                cur.execute("UPDATE users SET last_login = ?, login_count = ? WHERE id = ?", (llogin, lcount, ex["id"]))
            if not ex["location"]:
                cur.execute("UPDATE users SET location = ? WHERE id = ?", (loc, ex["id"]))
            if not ex["email"]:
                cur.execute("UPDATE users SET email = ? WHERE id = ?", (email, ex["id"]))

    # Update admin profile metadata nicely
    cur.execute(
        "UPDATE users SET full_name = CASE WHEN full_name = '' OR full_name IS NULL THEN 'System Administrator' ELSE full_name END, "
        "email = CASE WHEN email = '' OR email IS NULL THEN 'admin@sderms.bd' ELSE email END, "
        "location = CASE WHEN location = '' OR location IS NULL THEN 'Command HQ, Dhaka' ELSE location END, "
        "phone = CASE WHEN phone = '' OR phone IS NULL THEN '999 / 01700-000000' ELSE phone END "
        "WHERE username = 'admin'"
    )

    # Extra roads (nodes E, F)
    for a, b, d in [("C", "E", 3), ("D", "E", 4), ("B", "F", 5), ("E", "F", 2)]:
        if not cur.execute("SELECT id FROM roads WHERE from_location=? AND to_location=?", (a, b)).fetchone():
            cur.execute("INSERT INTO roads(from_location,to_location,distance,status) VALUES (?,?,?, 'OPEN')", (a, b, d))

    # Disasters
    seed_disasters = [
        ("Mirpur Flood 2026", "FLOOD", "Mirpur 2, Dhaka", "HIGH", 2800, "ACTIVE"),
        ("Chawkbazar Fire Emergency", "FIRE", "Old Dhaka", "HIGH", 640, "ACTIVE"),
        ("Uttara Sector-7 Waterlogging", "FLOOD", "Uttara, Dhaka", "MODERATE", 1250, "ACTIVE"),
        ("Ashulia Riverbank Surge", "FLOOD", "Savar / Ashulia", "HIGH", 1850, "ACTIVE"),
        ("Feni Flash Flood Alert", "FLOOD", "Feni Sadar", "CRITICAL", 4200, "ACTIVE"),
    ]
    for name, dtype, area, sev, aff, st in seed_disasters:
        if not cur.execute("SELECT id FROM disasters WHERE name = ?", (name,)).fetchone():
            cur.execute("INSERT INTO disasters(name,type,area,severity,affected_people,status) VALUES (?,?,?,?,?,?)", (name, dtype, area, sev, aff, st))

    # Shelters
    seed_shelters = [
        ("Mirpur Govt. College Shelter", "Mirpur 2, Dhaka", 600, 420),
        ("Rupnagar Model High School", "Rupnagar, Mirpur", 400, 185),
        ("Dhanmondi Govt. Boys Center", "Dhanmondi 27, Dhaka", 500, 210),
        ("Uttara Sector-4 Community Hall", "Uttara, Dhaka", 350, 310),
        ("Mohammadpur Relief Base", "Mohammadpur, Dhaka", 450, 120),
        ("Feni Pilot High School", "Feni Sadar", 800, 640),
    ]
    for name, loc, cap, occ in seed_shelters:
        if not cur.execute("SELECT id FROM shelters WHERE name = ?", (name,)).fetchone():
            cur.execute("INSERT INTO shelters(name,location,capacity,occupied) VALUES (?,?,?,?)", (name, loc, cap, occ))

    # Rescue teams
    seed_teams = [
        ("Alpha Boat Rescue Unit", "Water Rescue", 12, "Mirpur 1", "DISPATCHED"),
        ("Civil Defence Fire Squad", "Fire & Hazard", 10, "Old Dhaka", "DISPATCHED"),
        ("Medical Rapid Response", "Trauma & First Aid", 8, "Dhanmondi", "AVAILABLE"),
        ("Urban Search & Rescue B2", "Structural Rescue", 14, "Uttara", "AVAILABLE"),
        ("Relief Logistics Convoy", "Food & Water Supply", 9, "Tejgaon Hub", "AVAILABLE"),
    ]
    for name, spec, mem, loc, st in seed_teams:
        if not cur.execute("SELECT id FROM rescue_teams WHERE name = ?", (name,)).fetchone():
            cur.execute("INSERT INTO rescue_teams(name,specialization,members,current_location,status) VALUES (?,?,?,?,?)", (name, spec, mem, loc, st))

    # Volunteers
    seed_vols = [
        ("Sadia Afrin", "Medical First Aid", "Mirpur 10", "01712-100201", "YES"),
        ("Mahmudul Hasan", "Boat Navigation", "Gabtoli, Dhaka", "01819-200302", "YES"),
        ("Tasnim Chowdhury", "Food Distribution", "Dhanmondi", "01911-300403", "YES"),
        ("Imran Hossain", "Radio & Comms", "Uttara Sector 6", "01612-400504", "YES"),
        ("Nadia Rahman", "Nurse / Trauma Care", "Mohammadpur", "01713-500605", "YES"),
        ("Ariful Islam", "Heavy Driving & Supply", "Motijheel", "01814-600706", "NO"),
        ("Jannatul Ferdous", "Child & Elder Care", "Mirpur 2", "01515-700807", "YES"),
        ("Sajib Mia", "Search & Debris Clearing", "Ashulia", "01716-800908", "YES"),
    ]
    for name, skill, loc, contact, avail in seed_vols:
        if not cur.execute("SELECT id FROM volunteers WHERE name = ?", (name,)).fetchone():
            cur.execute("INSERT INTO volunteers(name,skill,location,contact,availability) VALUES (?,?,?,?,?)", (name, skill, loc, contact, avail))

    # Resources
    seed_res = [
        ("Emergency Rice Packs", "Food", 1400, "packs", 300),
        ("Safe Drinking Water", "Water", 3200, "liters", 600),
        ("ORS & First Aid Kits", "Medical", 420, "kits", 100),
        ("Dry Food Ration Boxes", "Food", 950, "boxes", 200),
        ("Thermal Blankets", "Shelter", 140, "pcs", 200),
        ("Solar Emergency Lanterns", "Equipment", 260, "pcs", 60),
    ]
    for name, cat, qty, unit, mstock in seed_res:
        if not cur.execute("SELECT id FROM resources WHERE name = ?", (name,)).fetchone():
            cur.execute("INSERT INTO resources(name,category,quantity,unit,minimum_stock) VALUES (?,?,?,?,?)", (name, cat, qty, unit, mstock))

    # Linked SOS requests posted BY specific users (user_id attached!)
    user_map = {r["username"]: r["id"] for r in cur.execute("SELECT id, username FROM users").fetchall()}
    seed_sos = [
        ("rafiqul", "Rafiqul Islam", "Mirpur 11, Block C", "Flood Rescue", 18, 4, 6, 1, 1, 90, "CRITICAL", "PENDING"),
        ("nusrat", "Nusrat Jahan", "Chawkbazar Lane 4", "Fire Alert", 12, 3, 2, 1, 0, 66, "HIGH", "DISPATCHED"),
        ("tanvir", "Tanvir Ahmed", "Uttara Sector 7", "Medical Assistance", 7, 2, 3, 0, 1, 34, "MODERATE", "PENDING"),
        ("farhana", "Farhana Yasmin", "Rupnagar Residential", "Food & Water", 25, 0, 8, 0, 1, 30, "LOW", "PENDING"),
        ("rakib", "Rakib Hasan", "Ashulia Bazar Road", "Boat Evacuation", 30, 1, 5, 0, 0, 26, "LOW", "PENDING"),
        ("mehedi", "Mehedi Karim", "Dhanmondi Lake Road", "Medical Rescue", 9, 3, 2, 1, 1, 76, "CRITICAL", "PENDING"),
        ("vol_sylhet", "Sadia Afrin", "Feni Sadar Ward 3", "Flood Rescue", 42, 2, 10, 1, 1, 90, "CRITICAL", "DISPATCHED"),
    ]
    for uname, rname, loc, etype, aff, inj, ce, lt, rs, score, lvl, st in seed_sos:
        uid = user_map.get(uname)
        ex = cur.execute("SELECT id, user_id FROM emergency_requests WHERE requester_name = ?", (rname,)).fetchone()
        if not ex:
            cur.execute(
                """INSERT INTO emergency_requests (
                    requester_name, location, emergency_type, people_affected, injured,
                    children_elderly, life_threat, resource_shortage, priority_score,
                    priority_level, status, user_id
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
                (rname, loc, etype, aff, inj, ce, lt, rs, score, lvl, st, uid),
            )
        elif not ex["user_id"] and uid:
            cur.execute("UPDATE emergency_requests SET user_id = ? WHERE id = ?", (uid, ex["id"]))

    conn.commit()
    conn.close()
