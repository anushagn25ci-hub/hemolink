"""HemoLink API. Also serves the built website, so only one server is needed."""
import asyncio, base64, binascii, hmac, hashlib, json, os, random, secrets, time
from contextlib import asynccontextmanager
from datetime import date, timedelta
from typing import Optional
from fastapi import FastAPI, HTTPException, Header, Depends, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
import db, ml
import matching as M

ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "hemolink@123")
LIVE = "('verified','notified','responded','coordination')"
OPEN = "('submitted','verified','notified','responded','coordination')"
MAX_DOC = 3 * 1024 * 1024


def fail(code, status=400):
    # errors are codes; the website translates them
    raise HTTPException(status, code)


# ---------- signed tokens ----------
def _sig(text):
    with db.tx() as c:
        key = c.execute("SELECT v FROM settings WHERE k='secret'").fetchone()[0]
    return hmac.new(key.encode(), text.encode(), hashlib.sha256).hexdigest()


def make_token(role, uid):
    body = f"{role}|{uid}|{int(time.time()) + 7 * 86400}"
    return f"{body}|{_sig(body)}"


def who(x_token: Optional[str] = Header(None)):
    p = (x_token or "").split("|")
    if len(p) != 4 or not hmac.compare_digest(p[3].encode(), _sig("|".join(p[:3])).encode()) or int(p[2]) < time.time():
        return None
    return p[0], int(p[1])


def need(*roles):
    def dep(a=Depends(who)):
        if not a or a[0] not in roles:
            fail("err_signin", 401)
        return a
    return dep


donor_only, requester_only, admin_only = need("donor"), need("requester"), need("admin")


# ---------- documents ----------
def save_doc(c, data_url, uid, rid=None):
    try:
        raw = base64.b64decode(data_url.split(",", 1)[1], validate=True)
    except (IndexError, binascii.Error):
        fail("err_file")
    if len(raw) > MAX_DOC:
        fail("err_file_size")
    mime = ("image/png" if raw.startswith(b"\x89PNG") else "image/jpeg" if raw.startswith(b"\xff\xd8\xff")
            else "application/pdf" if raw.startswith(b"%PDF") else None)
    if not mime:
        fail("err_file")
    c.execute("INSERT INTO docs(user_id,request_id,mime,data,created_at) VALUES(?,?,?,?,?)", (uid, rid, mime, raw, db.iso(db.now())))


# ---------- matching engine ----------
def get_request(c, rid):
    return c.execute("SELECT * FROM requests WHERE id=?", (rid,)).fetchone() or fail("err_notfound", 404)


def eligible_pool(c, r, groups):
    done = {x[0] for x in c.execute("SELECT donor_id FROM notifications WHERE request_id=?", (r["id"],))}
    t = db.now()
    rows = c.execute(f"SELECT d.*, u.name, u.area FROM donors d JOIN users u ON u.id=d.id WHERE blood_group IN ({','.join('?' * len(groups))})", groups)
    return [d for d in rows if d["id"] not in done and M.eligible(d, t)]


def add_alert(c, r, d, dist, direct=0):
    p, why = ml.score(d, dist, db.now())
    c.execute("INSERT OR IGNORE INTO notifications(request_id,donor_id,sent_at,stage,score,reasons,direct,distance,code) VALUES(?,?,?,?,?,?,?,?,?)",
              (r["id"], d["id"], db.iso(db.now()), r["stage"], p, json.dumps(why), direct, dist, f"{secrets.randbelow(10000):04d}"))
    c.execute("UPDATE donors SET responses_total=responses_total+1 WHERE id=?", (d["id"],))


def notify_stage(c, r):
    ring = M.RINGS[r["stage"]]
    groups = [r["blood_group"]] if r["stage"] == 0 or r["blood_group"] in M.RARE else M.COMPAT[r["blood_group"]]
    found = [(ml.score(d, dist, db.now())[0], d, dist)
             for d, dist in M.knn_nearest(r["lat"], r["lng"], eligible_pool(c, r, groups), k=40) if dist <= ring]
    found.sort(key=lambda x: -x[0])
    chosen = found[:min(12, M.BATCH[r["urgency"]] + 2 * (r["units"] - 1))]
    for _, d, dist in chosen:
        add_alert(c, r, d, dist)
    db.event(c, "system", "ev_alerted", f"{len(chosen)}|{ring}", r["id"])
    return len(chosen)


def escalate(c, rid, actor="system"):
    r = get_request(c, rid)
    if r["status"] not in ("verified", "notified") or r["stage"] >= len(M.RINGS) - 1:
        return -1
    c.execute("UPDATE requests SET stage=stage+1, stage_at=? WHERE id=?", (db.iso(db.now()), rid))
    r = get_request(c, rid)
    db.event(c, actor, "ev_widened", M.RINGS[r["stage"]], rid)
    n = notify_stage(c, r)
    if n:
        c.execute("UPDATE requests SET status='notified' WHERE id=?", (rid,))
    return n


def launch(c, rid, actor="system"):
    r = get_request(c, rid)
    t = db.iso(db.now())
    c.execute("UPDATE requests SET status='verified', stage=?, stage_at=? WHERE id=?", (M.start_stage(r["blood_group"]), t, rid))
    db.event(c, actor, "ev_approved", "", rid)
    n = notify_stage(c, get_request(c, rid))
    if n:
        c.execute("UPDATE requests SET status='notified' WHERE id=?", (rid,))
    while n == 0:
        n = escalate(c, rid)


def new_request(c, uid, patient, group, units, hospital, urgency, source, auto):
    if group not in M.COMPAT or urgency not in M.TIMEOUT or not 0 <= hospital < len(db.HOSPITALS) or not 1 <= units <= 10:
        fail("err_input")
    t = db.now()
    dup = c.execute(f"SELECT 1 FROM requests WHERE user_id=? AND blood_group=? AND hospital=? AND status IN {OPEN} AND created_at>?",
                    (uid, group, hospital, db.iso(t - timedelta(minutes=30)))).fetchone()
    lat, lng = db.HOSPITALS[hospital]
    rid = c.execute("INSERT INTO requests(user_id,patient,blood_group,units,hospital,lat,lng,urgency,source,status,created_at,duplicate) "
                    "VALUES(?,?,?,?,?,?,?,?,?,'submitted',?,?)",
                    (uid, patient, group, units, hospital, lat, lng, urgency, source, db.iso(t), int(bool(dup)))).lastrowid
    db.event(c, source, "ev_submitted", "", rid)
    if auto and not dup:
        launch(c, rid)
    return rid


# ---------- views ----------
def request_view(c, r, viewer):
    """viewer: 'owner', 'admin' or 'public'. Phone numbers appear only for admins and after a donor accepts."""
    rows = c.execute("SELECT n.*, u.name, u.phone, d.blood_group grp, d.lat dlat, d.lng dlng FROM notifications n "
                     "JOIN donors d ON d.id=n.donor_id JOIN users u ON u.id=n.donor_id WHERE request_id=? ORDER BY score DESC", (r["id"],)).fetchall()
    accepted = [n for n in rows if n["response"] == "accepted"]
    first = min(((M.parse(n["responded_at"]) - M.parse(r["created_at"])).total_seconds() for n in accepted), default=None)
    out = {k: r[k] for k in ("id", "status", "stage", "blood_group", "units", "hospital", "urgency", "created_at", "lat", "lng", "source")}
    out.update(ring_km=M.RINGS[r["stage"]], rings=M.RINGS, first_response_s=first,
               counts={"alerted": len(rows), "accepted": len(accepted), "declined": sum(n["response"] == "declined" for n in rows)})
    if viewer == "public":
        return out
    donors = []
    for n in rows:
        rnd = random.Random(n["donor_id"] * 7919)     # approximate blip, never the exact home
        x = {"nid": n["id"], "group": n["grp"], "response": n["response"], "distance": round(n["distance"], 1), "eta": n["eta"],
             "arrived": bool(n["arrived_at"]), "direct": bool(n["direct"]),
             "pos": [n["dlat"] + rnd.uniform(-.004, .004), n["dlng"] + rnd.uniform(-.004, .004)]}
        if viewer == "admin":
            x.update(name=n["name"], score=round(n["score"] * 100), reasons=json.loads(n["reasons"]))
        if n["response"] == "accepted":
            x.update(name=n["name"], phone=n["phone"])
        donors.append(x)
    left = None
    if r["status"] in ("verified", "notified") and r["stage"] < len(M.RINGS) - 1:
        left = max(0, M.TIMEOUT[r["urgency"]] - (db.now() - M.parse(r["stage_at"])).total_seconds())
    banks = []
    if r["stage"] >= len(M.RINGS) - 1 and not accepted and r["status"] in ("verified", "notified"):
        banks = sorted(({"i": i, "km": round(M.haversine(r["lat"], r["lng"], *b), 1)} for i, b in enumerate(db.BANKS)), key=lambda b: b["km"])
    out.update(patient=r["patient"], donors=donors, banks=banks, next_widening_s=left, flags=r["flags"], duplicate=bool(r["duplicate"]),
               compatible=M.COMPAT[r["blood_group"]],
               events=[dict(e) for e in c.execute("SELECT ts,code,value FROM events WHERE request_id=? ORDER BY id DESC", (r["id"],))])
    return out


def reliability(d):
    rate = d["responses_accepted"] / d["responses_total"] if d["responses_total"] else 0.5
    badges = [b for ok, b in [(d["donations"] >= 1, "badge_first"), (d["donations"] >= 5, "badge_saver"),
                              (rate >= .8 and d["responses_total"] >= 5, "badge_reliable"),
                              (d["blood_group"] in M.RARE or d["blood_group"].endswith("-"), "badge_rare")] if ok]
    return round(min(100, rate * 70 + min(d["donations"], 10) * 3)), badges


# ---------- app ----------
def widen_due():
    with db.tx() as c:
        for r in c.execute("SELECT * FROM requests WHERE status IN ('verified','notified')").fetchall():
            if (db.now() - M.parse(r["stage_at"])).total_seconds() >= M.TIMEOUT[r["urgency"]]:
                escalate(c, r["id"])


async def watchdog():
    while True:
        await asyncio.sleep(5)
        try:
            widen_due()
        except Exception as e:
            print("watchdog:", e)


@asynccontextmanager
async def lifespan(app):
    db.init()
    task = asyncio.create_task(watchdog())
    yield
    task.cancel()


app = FastAPI(title="HemoLink API", lifespan=lifespan)


@app.exception_handler(RequestValidationError)
async def bad_input(request, exc):
    return JSONResponse({"detail": "err_input"}, status_code=422)


@app.get("/api/meta")
def meta():
    return {"groups": list(M.COMPAT), "compat": M.COMPAT, "rare": sorted(M.RARE), "rings": M.RINGS,
            "hospitals": len(db.HOSPITALS), "areas": len(db.AREAS)}


@app.get("/api/stats")
def stats():
    with db.tx() as c:
        t = db.now()
        ds = c.execute("SELECT * FROM donors").fetchall()
        times = [(M.parse(x["a"]) - M.parse(x["c"])).total_seconds() for x in c.execute(
            "SELECT MIN(n.responded_at) a, r.created_at c FROM notifications n JOIN requests r ON r.id=n.request_id WHERE response='accepted' GROUP BY r.id")]
        return {"donors": len(ds), "ready": sum(M.eligible(d, t) for d in ds),
                "active": c.execute(f"SELECT COUNT(*) FROM requests WHERE status IN {LIVE}").fetchone()[0],
                "saved": c.execute("SELECT COUNT(*) FROM requests WHERE fulfilled=1").fetchone()[0],
                "avg_min": round(sum(times) / len(times) / 60, 1) if times else None}


@app.get("/api/board")
def board():
    with db.tx() as c:
        return [request_view(c, r, "public") for r in c.execute(f"SELECT * FROM requests WHERE status IN {LIVE} ORDER BY id DESC LIMIT 20").fetchall()]


# ---------- accounts ----------
class Register(BaseModel):
    role: str; name: str; phone: str; password: str; area: int = 0
    age: Optional[int] = None; weight: Optional[int] = None; blood_group: Optional[str] = None
    last_donation_days: Optional[int] = None; document: Optional[str] = None


class Login(BaseModel):
    role: str; phone: str; password: str


class AdminLogin(BaseModel):
    password: str


@app.post("/api/auth/register")
def register(b: Register):
    name = b.name.strip()
    if b.role not in ("donor", "requester") or not 2 <= len(name) <= 60 or not 0 <= b.area < len(db.AREAS):
        fail("err_input")
    if not (b.phone.isascii() and b.phone.isdigit() and len(b.phone) == 10):
        fail("err_phone")
    if len(b.password) < 8:
        fail("err_password")
    if b.role == "donor":
        if b.blood_group not in M.COMPAT or b.age is None or b.weight is None:
            fail("err_input")
        if not 18 <= b.age <= 65 or b.weight < 45:
            fail("err_donor_rules")
        if not b.document:
            fail("err_file_needed")
        if b.last_donation_days is not None and not 0 <= b.last_donation_days <= 20000:
            fail("err_input")
    t = db.now()
    with db.tx() as c:
        if c.execute("SELECT 1 FROM users WHERE role=? AND phone=?", (b.role, b.phone)).fetchone():
            fail("err_exists", 409)
        uid = c.execute("INSERT INTO users(role,name,phone,pw,area,created_at) VALUES(?,?,?,?,?,?)",
                        (b.role, name, b.phone, db.hash_pw(b.password), b.area, db.iso(t))).lastrowid
        if b.role == "donor":
            lat, lng = db.AREAS[b.area]
            last = db.iso(t - timedelta(days=b.last_donation_days)) if b.last_donation_days is not None else None
            c.execute("INSERT INTO donors(id,age,weight,blood_group,lat,lng,last_donation,status,status_expires,last_confirmed) "
                      "VALUES(?,?,?,?,?,?,?,'Available',?,?)",
                      (uid, b.age, b.weight, b.blood_group, lat, lng, last, db.iso(t + timedelta(hours=72)), db.iso(t)))
            save_doc(c, b.document, uid)
        db.event(c, b.role, "ev_registered")
    return {"token": make_token(b.role, uid)}


@app.post("/api/auth/login")
def login(b: Login):
    error = None
    with db.tx() as c:
        u = c.execute("SELECT * FROM users WHERE role=? AND phone=?", (b.role, b.phone)).fetchone()
        if not u:
            error = "err_login"
        elif u["locked_until"] and M.parse(u["locked_until"]) > db.now():
            error = "err_locked"
        elif not db.check_pw(b.password, u["pw"]):
            n = u["fails"] + 1
            c.execute("UPDATE users SET fails=?, locked_until=? WHERE id=?",
                      (0 if n >= 5 else n, db.iso(db.now() + timedelta(minutes=15)) if n >= 5 else None, u["id"]))
            error = "err_login"
        else:
            c.execute("UPDATE users SET fails=0, locked_until=NULL WHERE id=?", (u["id"],))
    if error:
        fail(error)
    return {"token": make_token(b.role, u["id"])}


_admin_fails = []


@app.post("/api/auth/admin")
def admin_login(b: AdminLogin):
    _admin_fails[:] = [x for x in _admin_fails if x > time.time() - 900]
    if len(_admin_fails) >= 5:
        fail("err_locked")
    if not hmac.compare_digest(b.password.encode(), ADMIN_PASSWORD.encode()):
        _admin_fails.append(time.time())
        fail("err_login")
    return {"token": make_token("admin", 0)}


# ---------- donor ----------
@app.get("/api/donor/me")
def donor_me(a=Depends(donor_only)):
    uid = a[1]
    with db.tx() as c:
        d = c.execute("SELECT d.*, u.name, u.phone, u.area FROM donors d JOIN users u ON u.id=d.id WHERE d.id=?", (uid,)).fetchone() or fail("err_signin", 401)
        label, fresh, cool = M.effective(d, db.now())
        score, badges = reliability(d)
        alerts = []
        for n in c.execute("SELECT n.*, r.blood_group, r.hospital, r.urgency, r.units, r.status rstatus, r.lat, r.lng, u.name rname, u.phone rphone "
                           "FROM notifications n JOIN requests r ON r.id=n.request_id JOIN users u ON u.id=r.user_id "
                           "WHERE n.donor_id=? ORDER BY n.id DESC LIMIT 15", (uid,)):
            x = {"nid": n["id"], "rid": n["request_id"], "group": n["blood_group"], "hospital": n["hospital"], "urgency": n["urgency"],
                 "units": n["units"], "distance": round(n["distance"], 1), "response": n["response"], "sent_at": n["sent_at"],
                 "direct": bool(n["direct"]), "arrived": bool(n["arrived_at"]), "open": n["rstatus"] not in ("closed", "rejected")}
            if n["response"] == "accepted" and x["open"]:
                x.update(code=n["code"], contact_name=n["rname"], contact_phone=n["rphone"], lat=n["lat"], lng=n["lng"])
            alerts.append(x)
        camps = [dict(k, booked=bool(c.execute("SELECT 1 FROM bookings WHERE camp_id=? AND donor_id=?", (k["id"], uid)).fetchone()),
                      taken=c.execute("SELECT COUNT(*) FROM bookings WHERE camp_id=?", (k["id"],)).fetchone()[0])
                 for k in c.execute("SELECT * FROM camps WHERE date>=? ORDER BY date", (date.today().isoformat(),)).fetchall()]
    return {"name": d["name"], "phone": d["phone"], "area": d["area"], "age": d["age"], "weight": d["weight"],
            "blood_group": d["blood_group"], "doc_status": d["doc_status"], "effective": label, "freshness": fresh, "cooling_days": cool,
            "last_confirmed": d["last_confirmed"], "donations": d["donations"], "lives": d["donations"] * 3, "score": score,
            "badges": badges, "accepted": d["responses_accepted"], "total": d["responses_total"], "alerts": alerts, "camps": camps}


class Status(BaseModel):
    status: str; hours: int = 72


@app.post("/api/donor/status")
def set_status(b: Status, a=Depends(donor_only)):
    if b.status not in ("Available", "Temporarily Unavailable", "Unavailable"):
        fail("err_input")
    t = db.now()
    with db.tx() as c:
        c.execute("UPDATE donors SET status=?, status_expires=?, last_confirmed=? WHERE id=?",
                  (b.status, db.iso(t + timedelta(hours=max(1, min(b.hours, 336)))), db.iso(t), a[1]))
    return {"ok": True}


class Document(BaseModel):
    document: str


@app.post("/api/donor/document")
def upload(b: Document, a=Depends(donor_only)):
    with db.tx() as c:
        save_doc(c, b.document, a[1])
        c.execute("UPDATE donors SET doc_status='pending' WHERE id=?", (a[1],))
    return {"ok": True}


class Reply(BaseModel):
    nid: int; accept: bool; eta: int = 30; healthy: bool = False


@app.post("/api/donor/respond")
def respond(b: Reply, a=Depends(donor_only)):
    t = db.now()
    with db.tx() as c:
        n = c.execute("SELECT n.*, r.status rstatus FROM notifications n JOIN requests r ON r.id=n.request_id WHERE n.id=? AND donor_id=?",
                      (b.nid, a[1])).fetchone()
        if not n or n["response"] != "pending" or n["rstatus"] in ("closed", "rejected"):
            fail("err_closed")
        if b.accept:
            d = c.execute("SELECT * FROM donors WHERE id=?", (a[1],)).fetchone()
            if not b.healthy or d["doc_status"] != "verified" or M.cooling_left(d, t):
                fail("err_health")
            eta = max(5, min(b.eta, 240))
            mins = (t - M.parse(n["sent_at"])).total_seconds() / 60
            c.execute("UPDATE notifications SET response='accepted', responded_at=?, eta=? WHERE id=?", (db.iso(t), eta, b.nid))
            c.execute("UPDATE donors SET avg_response_min=(avg_response_min*responses_accepted+?)/(responses_accepted+1), "
                      "responses_accepted=responses_accepted+1 WHERE id=?", (mins, a[1]))
            c.execute("UPDATE requests SET status='responded' WHERE id=? AND status IN ('verified','notified')", (n["request_id"],))
            db.event(c, "donor", "ev_accepted", eta, n["request_id"])
        else:
            c.execute("UPDATE notifications SET response='declined', responded_at=? WHERE id=?", (db.iso(t), b.nid))
            db.event(c, "donor", "ev_declined", "", n["request_id"])
    return {"ok": True}


@app.post("/api/donor/report/{nid}")
def report(nid: int, a=Depends(donor_only)):
    with db.tx() as c:
        n = c.execute("SELECT request_id FROM notifications WHERE id=? AND donor_id=?", (nid, a[1])).fetchone() or fail("err_notfound", 404)
        if not c.execute("SELECT 1 FROM events WHERE request_id=? AND code='ev_reported' AND value=?", (n[0], str(a[1]))).fetchone():
            c.execute("UPDATE requests SET flags=flags+1 WHERE id=?", (n[0],))
            db.event(c, "donor", "ev_reported", a[1], n[0])
    return {"ok": True}


@app.post("/api/camps/{cid}/book")
def book(cid: int, a=Depends(donor_only)):
    with db.tx() as c:
        k = c.execute("SELECT * FROM camps WHERE id=?", (cid,)).fetchone() or fail("err_notfound", 404)
        if c.execute("SELECT COUNT(*) FROM bookings WHERE camp_id=?", (cid,)).fetchone()[0] >= k["slots"]:
            fail("err_full")
        c.execute("INSERT OR IGNORE INTO bookings VALUES(?,?)", (cid, a[1]))
    return {"ok": True}


# ---------- requester ----------
class NewRequest(BaseModel):
    patient: str; blood_group: str; units: int; hospital: int; urgency: str; document: Optional[str] = None


@app.get("/api/requester/me")
def requester_me(a=Depends(requester_only)):
    with db.tx() as c:
        u = c.execute("SELECT * FROM users WHERE id=?", (a[1],)).fetchone() or fail("err_signin", 401)
        rows = c.execute("SELECT * FROM requests WHERE user_id=? ORDER BY id DESC LIMIT 20", (a[1],)).fetchall()
        return {"name": u["name"], "phone": u["phone"], "area": u["area"], "trusted": bool(u["trusted"]),
                "requests": [request_view(c, r, "public") for r in rows]}


@app.post("/api/requests")
def create(b: NewRequest, a=Depends(requester_only)):
    patient = b.patient.strip()
    if not 2 <= len(patient) <= 60:
        fail("err_input")
    with db.tx() as c:
        u = c.execute("SELECT * FROM users WHERE id=?", (a[1],)).fetchone()
        if c.execute(f"SELECT COUNT(*) FROM requests WHERE user_id=? AND status IN {OPEN}", (a[1],)).fetchone()[0] >= (20 if u["trusted"] else 3):
            fail("err_too_many")
        rid = new_request(c, a[1], patient, b.blood_group, b.units, b.hospital, b.urgency, "web", bool(u["trusted"]))
        if b.document:
            save_doc(c, b.document, a[1], rid)
    return {"id": rid}


def owned(c, rid, a):
    r = get_request(c, rid)
    if a[0] != "admin" and r["user_id"] != a[1]:
        fail("err_notfound", 404)
    return r


owner_or_admin = need("requester", "admin")


@app.get("/api/requests/{rid}")
def track(rid: int, a=Depends(owner_or_admin)):
    with db.tx() as c:
        return request_view(c, owned(c, rid, a), "admin" if a[0] == "admin" else "owner")


@app.get("/api/requests/{rid}/nearby")
def nearby(rid: int, a=Depends(requester_only)):
    """Ready, compatible donors not yet alerted. No names or numbers, only an initial."""
    with db.tx() as c:
        r = owned(c, rid, a)
        if r["status"] not in ("verified", "notified", "responded"):
            return []
        found = M.knn_nearest(r["lat"], r["lng"], eligible_pool(c, r, M.COMPAT[r["blood_group"]]), k=8)
        return [{"id": d["id"], "initial": d["name"][0], "group": d["blood_group"], "distance": round(km, 1), "area": d["area"],
                 "donations": d["donations"]} for d, km in found if km <= M.RINGS[-1]]


@app.post("/api/requests/{rid}/alert/{donor_id}")
def alert_donor(rid: int, donor_id: int, a=Depends(requester_only)):
    with db.tx() as c:
        r = owned(c, rid, a)
        if r["status"] not in ("verified", "notified", "responded"):
            fail("err_closed")
        if c.execute("SELECT COUNT(*) FROM notifications WHERE request_id=? AND direct=1", (rid,)).fetchone()[0] >= 10:
            fail("err_too_many")
        for d, km in M.knn_nearest(r["lat"], r["lng"], eligible_pool(c, r, M.COMPAT[r["blood_group"]]), k=500):
            if d["id"] == donor_id and km <= M.RINGS[-1]:
                add_alert(c, r, d, km, direct=1)
                c.execute("UPDATE requests SET status='notified' WHERE id=? AND status='verified'", (rid,))
                db.event(c, "requester", "ev_direct", "", rid)
                return {"ok": True}
        fail("err_notfound", 404)


class Code(BaseModel):
    code: str


def arrive(c, rid, nid):
    c.execute("UPDATE notifications SET arrived_at=? WHERE id=?", (db.iso(db.now()), nid))
    c.execute("UPDATE requests SET status='coordination' WHERE id=?", (rid,))
    db.event(c, "system", "ev_arrived", "", rid)


@app.post("/api/requests/{rid}/handover")
def handover(rid: int, b: Code, a=Depends(owner_or_admin)):
    """The donor shows a 4-digit code at the hospital; entering it proves the right person arrived."""
    with db.tx() as c:
        r = owned(c, rid, a)
        n = c.execute("SELECT id FROM notifications WHERE request_id=? AND response='accepted' AND arrived_at IS NULL AND code=?",
                      (rid, b.code.strip())).fetchone()
        if r["status"] not in ("responded", "coordination") or not n:
            fail("err_code")
        arrive(c, rid, n[0])
    return {"ok": True}


class Close(BaseModel):
    fulfilled: bool


@app.post("/api/requests/{rid}/close")
def close(rid: int, b: Close, a=Depends(owner_or_admin)):
    t = db.iso(db.now())
    with db.tx() as c:
        r = owned(c, rid, a)
        if r["status"] in ("closed", "rejected"):
            fail("err_closed")
        c.execute("UPDATE requests SET status='closed', closed_at=?, fulfilled=? WHERE id=?", (t, int(b.fulfilled), rid))
        if b.fulfilled:     # only donors confirmed at the hospital get the donation credited
            for x in c.execute("SELECT donor_id FROM notifications WHERE request_id=? AND arrived_at IS NOT NULL", (rid,)).fetchall():
                c.execute("UPDATE donors SET last_donation=?, donations=donations+1 WHERE id=?", (t, x[0]))
        db.event(c, a[0], "ev_closed", "", rid)
    return {"ok": True}


# ---------- admin ----------
@app.get("/api/admin/overview")
def overview(a=Depends(admin_only)):
    with db.tx() as c:
        t = db.now()
        ds = c.execute("SELECT * FROM donors").fetchall()

        def view(where):
            out = []
            for r in c.execute(f"SELECT r.*, u.name uname, u.phone uphone, u.trusted FROM requests r JOIN users u ON u.id=r.user_id WHERE {where} ORDER BY r.id DESC").fetchall():
                doc = c.execute("SELECT id FROM docs WHERE request_id=? ORDER BY id DESC", (r["id"],)).fetchone()
                out.append(request_view(c, r, "admin") | {"requester": r["uname"], "phone": r["uphone"], "trusted": bool(r["trusted"]),
                                                         "user_id": r["user_id"], "doc_id": doc[0] if doc else None})
            return out

        waiting = [dict(x) for x in c.execute(
            "SELECT u.id, u.name, u.phone, u.area, d.blood_group, d.age, d.weight, (SELECT MAX(id) FROM docs WHERE user_id=u.id AND request_id IS NULL) doc_id "
            "FROM donors d JOIN users u ON u.id=d.id WHERE d.doc_status='pending'")]
        demand = {g: 0 for g in M.COMPAT}
        for r in c.execute(f"SELECT blood_group, units FROM requests WHERE status IN {LIVE}"):
            demand[r[0]] += r[1]
        return {"pending": view("status='submitted'"), "live": view(f"status IN {LIVE}"), "donors": waiting,
                "supply": {g: sum(1 for d in ds if d["blood_group"] == g and M.eligible(d, t)) for g in M.COMPAT}, "demand": demand,
                "events": [dict(e) for e in c.execute("SELECT * FROM events ORDER BY id DESC LIMIT 60")]}


@app.get("/api/admin/docs/{doc_id}")
def get_doc(doc_id: int, a=Depends(admin_only)):
    with db.tx() as c:
        d = c.execute("SELECT * FROM docs WHERE id=?", (doc_id,)).fetchone() or fail("err_notfound", 404)
    return Response(d["data"], media_type=d["mime"], headers={"X-Content-Type-Options": "nosniff"})


class Review(BaseModel):
    approve: bool


@app.post("/api/admin/donors/{uid}")
def review_donor(uid: int, b: Review, a=Depends(admin_only)):
    with db.tx() as c:
        c.execute("UPDATE donors SET doc_status=? WHERE id=?", ("verified" if b.approve else "rejected", uid))
        db.event(c, "admin", "ev_doc_ok" if b.approve else "ev_doc_no")
    return {"ok": True}


@app.post("/api/admin/requests/{rid}")
def review_request(rid: int, b: Review, a=Depends(admin_only)):
    with db.tx() as c:
        if get_request(c, rid)["status"] != "submitted":
            fail("err_closed")
        if b.approve:
            launch(c, rid, "admin")
        else:
            c.execute("UPDATE requests SET status='rejected', closed_at=? WHERE id=?", (db.iso(db.now()), rid))
            db.event(c, "admin", "ev_rejected", "", rid)
    return {"ok": True}


@app.post("/api/admin/requests/{rid}/widen")
def widen(rid: int, a=Depends(admin_only)):
    with db.tx() as c:
        if escalate(c, rid, "admin") < 0:
            fail("err_max_ring")
    return {"ok": True}


@app.post("/api/admin/trust/{uid}")
def trust(uid: int, a=Depends(admin_only)):
    with db.tx() as c:
        c.execute("UPDATE users SET trusted=1 WHERE id=? AND role='requester'", (uid,))
    return {"ok": True}


class Camp(BaseModel):
    title: str; area: int; date: date; slots: int


@app.post("/api/admin/camps")
def add_camp(b: Camp, a=Depends(admin_only)):
    if not (2 <= len(b.title.strip()) <= 80 and 0 <= b.area < len(db.AREAS) and 1 <= b.slots <= 500 and b.date >= date.today()):
        fail("err_input")
    with db.tx() as c:
        c.execute("INSERT INTO camps(title,area,date,slots) VALUES(?,?,?,?)", (b.title.strip(), b.area, b.date.isoformat(), b.slots))
    return {"ok": True}


# ---------- HemoLink Node (ESP32): SOS button and RFID check-in ----------
NODE_KEY = os.getenv("NODE_KEY", "demo-node-key")


class SOS(BaseModel):
    key: str; blood_group: str; urgency: str = "Critical"; units: int = 1


class Tap(BaseModel):
    key: str; rfid: str


def node_auth(key):
    if not hmac.compare_digest(key.encode(), NODE_KEY.encode()):
        fail("err_signin", 401)


@app.post("/api/node/sos")
def sos(b: SOS):
    node_auth(b.key)
    with db.tx() as c:
        desk = c.execute("SELECT id FROM users WHERE role='requester' AND phone='9000000002'").fetchone()[0]
        rid = new_request(c, desk, "SOS", b.blood_group, b.units, 0, b.urgency, "node", True)
        n = c.execute("SELECT COUNT(*) FROM notifications WHERE request_id=?", (rid,)).fetchone()[0]
    return {"request_id": rid, "alerted": n, "line": f"{b.blood_group} SOS sent. {n} donors alerted"}


@app.post("/api/node/checkin")
def checkin(b: Tap):
    node_auth(b.key)
    with db.tx() as c:
        x = c.execute("SELECT n.id, n.request_id FROM notifications n JOIN requests r ON r.id=n.request_id JOIN donors d ON d.id=n.donor_id "
                      "WHERE d.rfid=? AND n.response='accepted' AND n.arrived_at IS NULL AND r.hospital=0 AND r.status IN ('responded','coordination') "
                      "ORDER BY n.id DESC", (b.rfid,)).fetchone()
        if not x:
            return {"ok": False, "line": "No open request for this card"}
        arrive(c, x["request_id"], x["id"])
    return {"ok": True, "line": "Welcome. Thank you"}


DIST = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "frontend", "dist")
if os.path.isdir(DIST):
    app.mount("/", StaticFiles(directory=DIST, html=True), name="site")
