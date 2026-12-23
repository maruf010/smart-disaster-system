from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import Any, Dict, Optional

from database import get_connection, init_db
from algorithms.risk_score import calculate_risk
from algorithms.dijkstra import build_graph, shortest_path
from algorithms.resource_allocation import proportional_allocation

app = FastAPI(title="SDERMS Python API", version="2.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class SdermsRequest(BaseModel):
    action: str
    payload: Optional[Dict[str, Any]] = {}


def row_to_dict(row):
    return dict(row) if row is not None else None


def rows_to_list(rows):
    return [dict(r) for r in rows]


def handle_action(action: str, payload: dict):
    init_db()
    conn = get_connection()
    cur = conn.cursor()

    try:
        if action == "login":
            username = (payload.get("username") or "").strip()
            password = (payload.get("password") or "").strip()
            user = cur.execute(
                "SELECT id, username, role, full_name, phone, email, location, created_at, last_login, login_count FROM users WHERE username = ? AND password = ?",
                (username, password),
            ).fetchone()
            if not user:
                return {"ok": False, "error": "Invalid username or password"}
            cur.execute(
                "UPDATE users SET last_login = CURRENT_TIMESTAMP, login_count = COALESCE(login_count, 0) + 1 WHERE id = ?",
                (user["id"],),
            )
            conn.commit()
            updated = cur.execute(
                "SELECT id, username, role, full_name, phone, email, location, created_at, last_login, login_count FROM users WHERE id = ?",
                (user["id"],),
            ).fetchone()
            return {"ok": True, "data": row_to_dict(updated)}

        elif action == "register":
            username = (payload.get("username") or "").strip()
            password = (payload.get("password") or "").strip()
            full_name = (payload.get("full_name") or "").strip()
            phone = (payload.get("phone") or "").strip()
            email = (payload.get("email") or "").strip()
            location = (payload.get("location") or "").strip()
            requested_role = (payload.get("role") or "CITIZEN").strip().upper()
            if requested_role not in ("CITIZEN", "VENDOR", "VOLUNTEER"):
                requested_role = "CITIZEN"
            if not username or not password:
                return {"ok": False, "error": "Username and password are required"}
            existing = cur.execute(
                "SELECT id FROM users WHERE username = ?", (username,)
            ).fetchone()
            if existing:
                return {"ok": False, "error": "Username already exists"}
            cur.execute(
                "INSERT INTO users (username, password, role, full_name, phone, email, location, last_login, login_count) VALUES (?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP, 1)",
                (username, password, requested_role, full_name, phone, email, location),
            )
            conn.commit()
            user_id = cur.lastrowid
            user = cur.execute(
                "SELECT id, username, role, full_name, phone, email, location, created_at, last_login, login_count FROM users WHERE id = ?",
                (user_id,),
            ).fetchone()
            return {"ok": True, "data": row_to_dict(user)}

        elif action == "list_users":
            rows = cur.execute(
                """
                SELECT u.id, u.username, u.role, u.full_name, u.phone, u.email, u.location,
                       u.created_at, u.last_login, COALESCE(u.login_count, 0) AS login_count,
                       COUNT(e.id) AS sos_count
                FROM users u
                LEFT JOIN emergency_requests e ON e.user_id = u.id
                GROUP BY u.id
                ORDER BY u.last_login DESC, u.id DESC
                """
            ).fetchall()
            return {"ok": True, "data": rows_to_list(rows)}

        elif action == "update_user_role":
            u_id = int(payload["id"])
            new_role = (payload.get("role") or "CITIZEN").strip().upper()
            if new_role not in ("ADMIN", "CITIZEN", "VENDOR", "VOLUNTEER"):
                return {"ok": False, "error": "Invalid role"}
            cur.execute("UPDATE users SET role = ? WHERE id = ?", (new_role, u_id))
            conn.commit()
            return {"ok": True, "data": {"id": u_id, "role": new_role}}

        elif action == "dashboard_summary":
            disasters = rows_to_list(
                cur.execute("SELECT * FROM disasters ORDER BY id DESC").fetchall()
            )
            emergencies = rows_to_list(
                cur.execute(
                    "SELECT * FROM emergency_requests ORDER BY priority_score DESC, id DESC"
                ).fetchall()
            )
            shelters = rows_to_list(
                cur.execute("SELECT * FROM shelters ORDER BY id DESC").fetchall()
            )
            rescue_teams = rows_to_list(
                cur.execute("SELECT * FROM rescue_teams ORDER BY id DESC").fetchall()
            )
            volunteers = rows_to_list(
                cur.execute("SELECT * FROM volunteers ORDER BY id DESC").fetchall()
            )
            resources = rows_to_list(
                cur.execute("SELECT * FROM resources ORDER BY id DESC").fetchall()
            )
            roads = rows_to_list(
                cur.execute("SELECT * FROM roads ORDER BY id ASC").fetchall()
            )

            active_disasters = [d for d in disasters if d.get("status") == "ACTIVE"]
            affected_people = sum(
                int(d.get("affected_people") or 0) for d in active_disasters
            )
            critical_requests = [
                e
                for e in emergencies
                if e.get("priority_level") == "CRITICAL" and e.get("status") != "RESOLVED"
            ]
            pending_requests = [e for e in emergencies if e.get("status") == "PENDING"]
            total_capacity = sum(int(s.get("capacity") or 0) for s in shelters)
            total_occupied = sum(int(s.get("occupied") or 0) for s in shelters)
            available_teams = [t for t in rescue_teams if t.get("status") == "AVAILABLE"]
            available_volunteers = [
                v for v in volunteers if v.get("availability") == "YES"
            ]
            open_roads = [r for r in roads if r.get("status") == "OPEN"]

            return {
                "ok": True,
                "data": {
                    "kpis": {
                        "active_disasters": len(active_disasters),
                        "affected_people": affected_people,
                        "critical_requests": len(critical_requests),
                        "pending_requests": len(pending_requests),
                        "total_requests": len(emergencies),
                        "shelter_capacity": total_capacity,
                        "shelter_occupied": total_occupied,
                        "available_teams": len(available_teams),
                        "total_teams": len(rescue_teams),
                        "available_volunteers": len(available_volunteers),
                        "total_volunteers": len(volunteers),
                        "open_roads": len(open_roads),
                        "total_roads": len(roads),
                        "total_users": cur.execute("SELECT COUNT(*) AS c FROM users").fetchone()["c"],
                    },
                    "active_disasters": active_disasters,
                    "top_emergencies": emergencies[:8],
                    "shelters": shelters,
                    "resources": resources,
                },
            }

        elif action == "calculate_risk":
            score, level = calculate_risk(
                bool(payload.get("life_threat", False)),
                int(payload.get("injured", 0)),
                int(payload.get("children_elderly", 0)),
                int(payload.get("people_affected", 0)),
                bool(payload.get("resource_shortage", False)),
            )
            return {"ok": True, "data": {"score": score, "level": level}}

        elif action == "create_emergency":
            life_threat = 1 if payload.get("life_threat") else 0
            resource_shortage = 1 if payload.get("resource_shortage") else 0
            injured = int(payload.get("injured", 0))
            children_elderly = int(payload.get("children_elderly", 0))
            people_affected = int(payload.get("people_affected", 0))

            score, level = calculate_risk(
                bool(life_threat),
                injured,
                children_elderly,
                people_affected,
                bool(resource_shortage),
            )

            cur.execute(
                """
                INSERT INTO emergency_requests (
                    disaster_id, requester_name, location, emergency_type,
                    people_affected, injured, children_elderly, life_threat,
                    resource_shortage, priority_score, priority_level, status, user_id
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'PENDING', ?)
                """,
                (
                    payload.get("disaster_id") or None,
                    (payload.get("requester_name") or "Anonymous Citizen").strip(),
                    (payload.get("location") or "").strip(),
                    (payload.get("emergency_type") or "RESCUE").strip(),
                    people_affected,
                    injured,
                    children_elderly,
                    life_threat,
                    resource_shortage,
                    score,
                    level,
                    payload.get("user_id") or None,
                ),
            )
            conn.commit()
            new_row = cur.execute(
                "SELECT * FROM emergency_requests WHERE id = ?", (cur.lastrowid,)
            ).fetchone()
            return {"ok": True, "data": row_to_dict(new_row)}

        elif action == "list_emergencies":
            user_id = payload.get("user_id")
            if user_id:
                rows = cur.execute(
                    "SELECT * FROM emergency_requests WHERE user_id = ? ORDER BY id DESC",
                    (int(user_id),),
                ).fetchall()
            else:
                rows = cur.execute(
                    "SELECT * FROM emergency_requests ORDER BY priority_score DESC, id DESC"
                ).fetchall()
            return {"ok": True, "data": rows_to_list(rows)}

        elif action == "update_emergency_status":
            req_id = int(payload["id"])
            status = (payload.get("status") or "PENDING").upper()
            cur.execute(
                "UPDATE emergency_requests SET status = ? WHERE id = ?",
                (status, req_id),
            )
            conn.commit()
            return {"ok": True, "data": {"id": req_id, "status": status}}

        elif action == "list_disasters":
            rows = cur.execute("SELECT * FROM disasters ORDER BY id DESC").fetchall()
            return {"ok": True, "data": rows_to_list(rows)}

        elif action == "create_disaster":
            cur.execute(
                """
                INSERT INTO disasters (name, type, area, severity, affected_people, status)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    payload["name"].strip(),
                    payload["type"].strip(),
                    payload["area"].strip(),
                    payload["severity"].strip().upper(),
                    int(payload.get("affected_people", 0)),
                    payload.get("status", "ACTIVE").strip().upper(),
                ),
            )
            conn.commit()
            row = cur.execute(
                "SELECT * FROM disasters WHERE id = ?", (cur.lastrowid,)
            ).fetchone()
            return {"ok": True, "data": row_to_dict(row)}

        elif action == "update_disaster_status":
            d_id = int(payload["id"])
            status = payload["status"].strip().upper()
            cur.execute("UPDATE disasters SET status = ? WHERE id = ?", (status, d_id))
            conn.commit()
            return {"ok": True, "data": {"id": d_id, "status": status}}

        elif action == "list_shelters":
            rows = cur.execute("SELECT * FROM shelters ORDER BY id DESC").fetchall()
            return {"ok": True, "data": rows_to_list(rows)}

        elif action == "create_shelter":
            cur.execute(
                "INSERT INTO shelters (name, location, capacity, occupied) VALUES (?, ?, ?, ?)",
                (
                    payload["name"].strip(),
                    payload["location"].strip(),
                    int(payload["capacity"]),
                    int(payload.get("occupied", 0)),
                ),
            )
            conn.commit()
            row = cur.execute(
                "SELECT * FROM shelters WHERE id = ?", (cur.lastrowid,)
            ).fetchone()
            return {"ok": True, "data": row_to_dict(row)}

        elif action == "update_shelter_occupancy":
            s_id = int(payload["id"])
            occupied = int(payload["occupied"])
            cur.execute("UPDATE shelters SET occupied = ? WHERE id = ?", (occupied, s_id))
            conn.commit()
            return {"ok": True, "data": {"id": s_id, "occupied": occupied}}

        elif action == "best_fit_shelter":
            required = int(payload.get("required_people", 1))
            shelters = rows_to_list(cur.execute("SELECT * FROM shelters").fetchall())
            candidates = []
            for s in shelters:
                avail = int(s["capacity"]) - int(s["occupied"])
                if avail >= required:
                    s_copy = dict(s)
                    s_copy["available_beds"] = avail
                    s_copy["slack"] = avail - required
                    candidates.append(s_copy)
            candidates.sort(key=lambda x: x["slack"])
            return {
                "ok": True,
                "data": {
                    "best": candidates[0] if candidates else None,
                    "alternatives": candidates[1:4],
                },
            }

        elif action == "list_roads":
            rows = cur.execute("SELECT * FROM roads ORDER BY id ASC").fetchall()
            return {"ok": True, "data": rows_to_list(rows)}

        elif action == "create_road":
            cur.execute(
                "INSERT INTO roads (from_location, to_location, distance, status) VALUES (?, ?, ?, ?)",
                (
                    payload["from_location"].strip(),
                    payload["to_location"].strip(),
                    float(payload["distance"]),
                    payload.get("status", "OPEN").strip().upper(),
                ),
            )
            conn.commit()
            row = cur.execute(
                "SELECT * FROM roads WHERE id = ?", (cur.lastrowid,)
            ).fetchone()
            return {"ok": True, "data": row_to_dict(row)}

        elif action == "toggle_road_status":
            r_id = int(payload["id"])
            status = payload["status"].strip().upper()
            cur.execute("UPDATE roads SET status = ? WHERE id = ?", (status, r_id))
            conn.commit()
            return {"ok": True, "data": {"id": r_id, "status": status}}

        elif action == "shortest_route":
            start = (payload.get("start") or "").strip()
            end = (payload.get("end") or "").strip()
            roads = rows_to_list(cur.execute("SELECT * FROM roads").fetchall())
            graph = build_graph(roads)
            cost, path = shortest_path(graph, start, end)
            return {
                "ok": True,
                "data": {
                    "found": cost is not None,
                    "distance": cost,
                    "path": path,
                    "nodes": sorted(
                        list(
                            {r["from_location"] for r in roads}
                            | {r["to_location"] for r in roads}
                        )
                    ),
                },
            }

        elif action == "list_resources":
            rows = cur.execute("SELECT * FROM resources ORDER BY id DESC").fetchall()
            allocs = cur.execute(
                """
                SELECT ra.*, r.name AS resource_name, r.unit AS resource_unit
                FROM resource_allocations ra
                LEFT JOIN resources r ON ra.resource_id = r.id
                ORDER BY ra.id DESC LIMIT 30
                """
            ).fetchall()
            return {
                "ok": True,
                "data": {
                    "resources": rows_to_list(rows),
                    "allocations": rows_to_list(allocs),
                },
            }

        elif action == "create_resource":
            cur.execute(
                "INSERT INTO resources (name, category, quantity, unit, minimum_stock) VALUES (?, ?, ?, ?, ?)",
                (
                    payload["name"].strip(),
                    payload["category"].strip(),
                    float(payload["quantity"]),
                    payload["unit"].strip(),
                    float(payload.get("minimum_stock", 0)),
                ),
            )
            conn.commit()
            row = cur.execute(
                "SELECT * FROM resources WHERE id = ?", (cur.lastrowid,)
            ).fetchone()
            return {"ok": True, "data": row_to_dict(row)}

        elif action == "allocate_resource":
            resource_id = int(payload["resource_id"])
            total_to_allocate = float(payload["total_quantity"])
            areas = payload.get("areas") or {}
            area_pops = {str(k): int(v) for k, v in areas.items() if int(v) > 0}
            if not area_pops:
                return {
                    "ok": False,
                    "error": "Provide at least one area with population > 0",
                }
            res = cur.execute(
                "SELECT * FROM resources WHERE id = ?", (resource_id,)
            ).fetchone()
            if not res:
                return {"ok": False, "error": "Resource not found"}
            if float(res["quantity"]) < total_to_allocate:
                return {"ok": False, "error": "Insufficient stock in inventory"}

            allocation = proportional_allocation(total_to_allocate, area_pops)
            for area, qty in allocation.items():
                cur.execute(
                    "INSERT INTO resource_allocations (resource_id, area, population, allocated_quantity) VALUES (?, ?, ?, ?)",
                    (resource_id, area, area_pops[area], qty),
                )
            cur.execute(
                "UPDATE resources SET quantity = quantity - ? WHERE id = ?",
                (total_to_allocate, resource_id),
            )
            conn.commit()
            return {"ok": True, "data": allocation}

        elif action == "list_rescue_teams":
            rows = cur.execute("SELECT * FROM rescue_teams ORDER BY id DESC").fetchall()
            return {"ok": True, "data": rows_to_list(rows)}

        elif action == "create_rescue_team":
            cur.execute(
                "INSERT INTO rescue_teams (name, specialization, members, current_location, status) VALUES (?, ?, ?, ?, ?)",
                (
                    payload["name"].strip(),
                    payload["specialization"].strip(),
                    int(payload.get("members", 1)),
                    payload["current_location"].strip(),
                    payload.get("status", "AVAILABLE").strip().upper(),
                ),
            )
            conn.commit()
            row = cur.execute(
                "SELECT * FROM rescue_teams WHERE id = ?", (cur.lastrowid,)
            ).fetchone()
            return {"ok": True, "data": row_to_dict(row)}

        elif action == "update_rescue_team_status":
            t_id = int(payload["id"])
            status = payload["status"].strip().upper()
            cur.execute("UPDATE rescue_teams SET status = ? WHERE id = ?", (status, t_id))
            conn.commit()
            return {"ok": True, "data": {"id": t_id, "status": status}}

        elif action == "list_volunteers":
            rows = cur.execute("SELECT * FROM volunteers ORDER BY id DESC").fetchall()
            return {"ok": True, "data": rows_to_list(rows)}

        elif action == "create_volunteer":
            cur.execute(
                "INSERT INTO volunteers (name, skill, location, contact, availability) VALUES (?, ?, ?, ?, ?)",
                (
                    payload["name"].strip(),
                    payload["skill"].strip(),
                    payload["location"].strip(),
                    (payload.get("contact") or "").strip(),
                    payload.get("availability", "YES").strip().upper(),
                ),
            )
            conn.commit()
            row = cur.execute(
                "SELECT * FROM volunteers WHERE id = ?", (cur.lastrowid,)
            ).fetchone()
            return {"ok": True, "data": row_to_dict(row)}

        elif action == "toggle_volunteer_availability":
            v_id = int(payload["id"])
            availability = payload["availability"].strip().upper()
            cur.execute(
                "UPDATE volunteers SET availability = ? WHERE id = ?",
                (availability, v_id),
            )
            conn.commit()
            return {"ok": True, "data": {"id": v_id, "availability": availability}}

        else:
            return {"ok": False, "error": f"Unknown action: {action}"}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}
    finally:
        conn.close()


@app.get("/")
def healthcheck():
    return {"ok": True, "service": "SDERMS Python API"}


@app.get("/api/sderms")
def sderms_get(action: str = Query("dashboard_summary")):
    return handle_action(action, {})


@app.post("/api/sderms")
def sderms_post(req: SdermsRequest):
    return handle_action(req.action, req.payload or {})
