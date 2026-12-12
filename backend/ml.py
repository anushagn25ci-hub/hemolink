"""Explainable response-likelihood model (decision support only, never a medical decision).
Trained at start-up on SIMULATED history, as allowed by the project scope. Swap in real
response logs from the `notifications` table once the system has collected enough."""
from datetime import datetime, timedelta
import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler


def _train():
    r = np.random.default_rng(7); n = 4000
    X = np.c_[r.gamma(2, 5, n), r.integers(0, 2, n), r.uniform(0, 96, n),
              r.beta(2, 2, n), r.gamma(3, 6, n), r.poisson(3, n)]
    z = -0.09 * X[:, 0] - 0.7 * X[:, 1] - 0.015 * X[:, 2] + 2.2 * X[:, 3] - 0.02 * X[:, 4] + 0.12 * X[:, 5] + 0.3
    y = (r.random(n) < 1 / (1 + np.exp(-z))).astype(int)
    sc = StandardScaler().fit(X)
    return sc, LogisticRegression().fit(sc.transform(X), y)


_scaler, _model = _train()
# reasons are returned as codes so the website can show them in the chosen language
_CODES = ["distance", "night", "confirmed", "rate", "reply", "donations"]


def score(d, dist, t):
    hour = (t + timedelta(hours=5, minutes=30)).hour  # IST
    total = d["responses_total"]
    x = np.array([[dist, float(hour >= 22 or hour < 6),
                   (t - datetime.fromisoformat(d["last_confirmed"])).total_seconds() / 3600,
                   d["responses_accepted"] / total if total else 0.5,
                   d["avg_response_min"] or 20, d["donations"]]])
    xs = _scaler.transform(x)
    contrib = xs[0] * _model.coef_[0]
    top = np.argsort(-np.abs(contrib))[:3]
    values = [round(dist, 1), int(x[0][1]), round(x[0][2]), round(x[0][3] * 100), round(x[0][4]), int(x[0][5])]
    return float(_model.predict_proba(xs)[0, 1]), [
        {"code": _CODES[i], "value": values[i], "impact": round(float(contrib[i]), 2)} for i in top]
