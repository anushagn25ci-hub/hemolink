"""Blood-group compatibility, distance, availability and progressive-ring rules."""
import math
from datetime import datetime
import numpy as np
from sklearn.neighbors import NearestNeighbors

# recipient -> donor groups that can give red cells
COMPAT = {
    "O-": ["O-"], "O+": ["O+", "O-"],
    "A-": ["A-", "O-"], "A+": ["A+", "A-", "O+", "O-"],
    "B-": ["B-", "O-"], "B+": ["B+", "B-", "O+", "O-"],
    "AB-": ["AB-", "A-", "B-", "O-"],
    "AB+": ["AB+", "AB-", "A+", "A-", "B+", "B-", "O+", "O-"],
    "Bombay (hh)": ["Bombay (hh)"], "Rh-null": ["Rh-null"],
}
RARE = {"Bombay (hh)", "Rh-null"}
RINGS = [5, 10, 25, 50]                                   # km, widened one step at a time
TIMEOUT = {"Critical": 60, "Urgent": 120, "Planned": 300}  # seconds before auto-widening (demo scale)
BATCH = {"Critical": 8, "Urgent": 5, "Planned": 3}         # donors alerted per step
COOLING_DAYS = 90


def start_stage(group):
    """Rare groups search wide at once, negative groups start at 10 km, the rest at 5 km."""
    return 3 if group in RARE else 1 if group.endswith("-") else 0


def haversine(lat1, lng1, lat2, lng2):
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lng2 - lng1) / 2) ** 2
    return 12742 * math.asin(math.sqrt(a))


def parse(s):
    return datetime.fromisoformat(s) if s else None


def cooling_left(d, t):
    ld = parse(d["last_donation"])
    return max(0, COOLING_DAYS - (t - ld).days) if ld else 0


def effective(d, t):
    """-> (label, freshness 0..1, cooling_days_left). Freshness drives the donor 'heartbeat'."""
    cool = cooling_left(d, t)
    if cool:
        return "Cooling", 0.0, cool
    if d["status"] == "Unavailable":
        return "Unavailable", 0.0, 0
    exp, conf = parse(d["status_expires"]), parse(d["last_confirmed"])
    if exp <= t:
        return "Needs reconfirm", 0.0, 0
    span = max((exp - conf).total_seconds(), 1)
    return d["status"], round(max(0.05, min(1, (exp - t).total_seconds() / span)), 2), 0


def eligible(d, t):
    return (d["doc_status"] == "verified" and effective(d, t)[0] == "Available"
            and 18 <= d["age"] <= 65 and d["weight"] >= 45)


def knn_nearest(lat, lng, donors, k=40):
    """K-Nearest Neighbours (ball tree, haversine metric): the k donors closest to the hospital.
    Returns [(donor, distance_km)] nearest first. The ML model then ranks these by response likelihood."""
    if not donors:
        return []
    X = np.radians([[d["lat"], d["lng"]] for d in donors])
    nn = NearestNeighbors(n_neighbors=min(k, len(donors)), algorithm="ball_tree", metric="haversine").fit(X)
    dist, idx = nn.kneighbors(np.radians([[lat, lng]]))
    return [(donors[i], float(r) * 6371.0088) for r, i in zip(dist[0], idx[0])]
