"""SQLite storage for HemoLink. The database file is created on first start."""
import base64, hashlib, hmac, os, random, secrets, sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone

PATH = os.getenv("DB_PATH", os.path.join(os.path.dirname(os.path.abspath(__file__)), "hemolink.db"))

# Approximate coordinates and sample blood banks for the demo. Verify before real use.
HOSPITALS = [(12.9634, 77.5755), (12.9855, 77.6045), (12.9430, 77.5970), (12.9298, 77.6196), (12.9591, 77.6482), (12.8056, 77.6967)]
AREAS = [(12.9308, 77.5838), (12.9916, 77.5530), (12.9784, 77.6408), (12.9352, 77.6245), (12.9698, 77.7500),
         (13.1007, 77.5963), (12.9254, 77.5155), (13.0358, 77.5970), (12.9255, 77.5468), (13.0035, 77.5643)]
BANKS = [(12.9857, 77.6057), (12.9308, 77.5838), (12.9698, 77.7500)]

SCHEMA = """
CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, role TEXT, name TEXT, phone TEXT, pw TEXT, area INT DEFAULT 0,
  trusted INT DEFAULT 0, fails INT DEFAULT 0, locked_until TEXT, created_at TEXT, UNIQUE(role, phone));
CREATE TABLE IF NOT EXISTS donors(id INTEGER PRIMARY KEY, age INT, weight INT, blood_group TEXT, lat REAL, lng REAL,
  last_donation TEXT, status TEXT, status_expires TEXT, last_confirmed TEXT, donations INT DEFAULT 0,
  responses_total INT DEFAULT 0, responses_accepted INT DEFAULT 0, avg_response_min REAL DEFAULT 20,
  rfid TEXT, doc_status TEXT DEFAULT 'pending');
CREATE TABLE IF NOT EXISTS docs(id INTEGER PRIMARY KEY, user_id INT, request_id INT, mime TEXT, data BLOB, created_at TEXT);
CREATE TABLE IF NOT EXISTS requests(id INTEGER PRIMARY KEY, user_id INT, patient TEXT, blood_group TEXT, units INT,
  hospital INT, lat REAL, lng REAL, urgency TEXT, source TEXT, status TEXT, stage INT DEFAULT 0, stage_at TEXT,
  created_at TEXT, closed_at TEXT, flags INT DEFAULT 0, duplicate INT DEFAULT 0, fulfilled INT);
CREATE TABLE IF NOT EXISTS notifications(id INTEGER PRIMARY KEY, request_id INT, donor_id INT, sent_at TEXT, stage INT,
  score REAL, reasons TEXT, direct INT DEFAULT 0, response TEXT DEFAULT 'pending', responded_at TEXT, eta INT,
  arrived_at TEXT, distance REAL, code TEXT, UNIQUE(request_id, donor_id));
CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY, ts TEXT, actor TEXT, code TEXT, value TEXT, request_id INT);
CREATE TABLE IF NOT EXISTS camps(id INTEGER PRIMARY KEY, title TEXT, area INT, date TEXT, slots INT);
CREATE TABLE IF NOT EXISTS bookings(camp_id INT, donor_id INT, UNIQUE(camp_id, donor_id));
CREATE TABLE IF NOT EXISTS settings(k TEXT PRIMARY KEY, v TEXT);
"""


def now(): return datetime.now(timezone.utc)
def iso(d): return d.isoformat()


def hash_pw(password, salt=None):
    salt = salt or secrets.token_hex(16)
    return salt + "$" + hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=2 ** 14, r=8, p=1).hex()


def check_pw(password, stored):
    return hmac.compare_digest(hash_pw(password, stored.split("$")[0]), stored)


@contextmanager
def tx():
    c = sqlite3.connect(PATH, timeout=15, isolation_level=None, check_same_thread=False)
    c.row_factory = sqlite3.Row
    try:
        c.execute("BEGIN IMMEDIATE")
        yield c
        c.execute("COMMIT")
    except BaseException:
        if c.in_transaction:
            c.execute("ROLLBACK")
        raise
    finally:
        c.close()


def event(c, actor, code, value="", rid=None):
    c.execute("INSERT INTO events(ts,actor,code,value,request_id) VALUES(?,?,?,?,?)", (iso(now()), actor, code, str(value), rid))


def init():
    c = sqlite3.connect(PATH)
    c.executescript(SCHEMA)
    c.close()
    with tx() as c:
        if not c.execute("SELECT 1 FROM settings WHERE k='secret'").fetchone():
            c.execute("INSERT INTO settings VALUES('secret',?)", (secrets.token_hex(32),))
            seed(c)


# 1x1 PNG used as the placeholder proof for sample donors
SAMPLE_DOC = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhWpQ1wAAAABJRU5ErkJggg==")


def seed(c):
    R, t = random.Random(42), now()
    first = "Anil Asha Bharat Chitra Deepak Divya Farhan Geeta Harish Isha Kiran Lakshmi Manoj Nandini Omkar Pooja Rahul Sneha Tarun Usha".split()
    last = "Gowda Rao Shetty Naik Kumar Reddy Hegde Iyer Patil Khan Nair Murthy".split()
    bag = [g for g, w in [("O+", 33), ("B+", 28), ("A+", 22), ("AB+", 7), ("O-", 3), ("B-", 3), ("A-", 3), ("AB-", 1)] for _ in range(w)]
    pw = hash_pw("demo@1234")

    def donor(name, phone, group, area, lat, lng, fresh=False, rfid=None, doc="verified"):
        uid = c.execute("INSERT INTO users(role,name,phone,pw,area,created_at) VALUES('donor',?,?,?,?,?)",
                        (name, phone, pw, area, iso(t))).lastrowid
        conf = t - timedelta(hours=R.uniform(0, 2) if fresh else R.uniform(0, 60))
        status = "Available" if fresh or R.random() > .2 else "Unavailable"
        total = R.randint(3, 14)
        c.execute("INSERT INTO donors VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                  (uid, R.randint(19, 52), R.randint(50, 85), group, lat, lng,
                   None if fresh or R.random() < .5 else iso(t - timedelta(days=R.choice([30, 100, 200, 400]))),
                   status, iso(conf + timedelta(hours=168)), iso(conf), R.randint(1, 8), total,
                   R.randint(total // 2, total), round(R.uniform(3, 30), 1), rfid, doc))
        c.execute("INSERT INTO docs(user_id,mime,data,created_at) VALUES(?,'image/png',?,?)", (uid, SAMPLE_DOC, iso(t)))
        return uid

    for i in range(70):
        a = R.randrange(len(AREAS))
        donor(f"{R.choice(first)} {R.choice(last)}", f"98{R.randint(10000000, 99999999)}", R.choice(bag), a,
              AREAS[a][0] + R.gauss(0, .014), AREAS[a][1] + R.gauss(0, .014))
    donor("Anusha Demo", "9800000001", "O+", 0, 12.9500, 77.5800, True, "RFID-0001")
    donor("Abhiram Demo", "9800000002", "B+", 2, 12.9700, 77.5900, True, "RFID-0002")
    donor("Vaishak Demo", "9800000003", "A+", 3, 12.9400, 77.6000, True, "RFID-0003")
    donor("Rare Demo", "9800000091", "Bombay (hh)", 5, 13.15, 77.60, True)
    donor("Golden Demo", "9800000092", "Rh-null", 6, 12.80, 77.52, True)
    c.execute("INSERT INTO users(role,name,phone,pw,area,trusted,created_at) VALUES('requester','Demo Requester','9000000001',?,0,0,?)", (pw, iso(t)))
    c.execute("INSERT INTO users(role,name,phone,pw,area,trusted,created_at) VALUES('requester','Hospital Desk','9000000002',?,0,1,?)", (pw, iso(t)))
    for title, area, days in [("camp_college", 6, 7), ("camp_community", 0, 29), ("camp_thal", 2, 43)]:
        c.execute("INSERT INTO camps(title,area,date,slots) VALUES(?,?,?,40)", (title, area, (t + timedelta(days=days)).date().isoformat()))
