"""Hypothesis tests in pure Python (no SciPy), so results are computed by code, never by a model."""
import math
from statistics import mean, stdev


def _betacf(a, b, x, it=300, eps=3e-14):
    qab, qap, qam = a + b, a + 1, a - 1
    c, d = 1.0, 1 - qab * x / qap
    d = 1 / (d if abs(d) > 1e-300 else 1e-300)
    h = d
    for m in range(1, it + 1):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1 + aa * d; d = 1 / (d if abs(d) > 1e-300 else 1e-300)
        c = 1 + aa / c if abs(1 + aa / c) > 1e-300 else 1e-300
        h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1 + aa * d; d = 1 / (d if abs(d) > 1e-300 else 1e-300)
        c = 1 + aa / c if abs(1 + aa / c) > 1e-300 else 1e-300
        de = d * c
        h *= de
        if abs(de - 1) < eps:
            break
    return h


def betainc(a, b, x):
    """Regularized incomplete beta I_x(a, b)."""
    if x <= 0:
        return 0.0
    if x >= 1:
        return 1.0
    lb = math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b) + a * math.log(x) + b * math.log(1 - x)
    if x < (a + 1) / (a + b + 2):
        return math.exp(lb) * _betacf(a, b, x) / a
    return 1 - math.exp(lb) * _betacf(b, a, 1 - x) / b


def t_two_sided_p(t, df):
    return betainc(df / 2, 0.5, df / (df + t * t))


def welch_t(a, b):
    """Two independent groups. Returns t, df, p, mean difference and Cohen's d."""
    na, nb = len(a), len(b)
    va, vb = stdev(a) ** 2, stdev(b) ** 2
    se = math.sqrt(va / na + vb / nb)
    t = (mean(a) - mean(b)) / se
    df = (va / na + vb / nb) ** 2 / ((va / na) ** 2 / (na - 1) + (vb / nb) ** 2 / (nb - 1))
    sp = math.sqrt(((na - 1) * va + (nb - 1) * vb) / (na + nb - 2))
    return {"test": "Welch two-sample t-test", "t": t, "df": df, "p": t_two_sided_p(t, df),
            "diff": mean(a) - mean(b), "effect_d": (mean(a) - mean(b)) / sp if sp else 0.0, "n": [na, nb]}


def paired_t(a, b):
    """Same subjects measured twice. Returns t, df, p, mean difference and d_z."""
    d = [x - y for x, y in zip(a, b)]
    n = len(d)
    sd = stdev(d)
    t = mean(d) / (sd / math.sqrt(n))
    return {"test": "Paired t-test", "t": t, "df": n - 1, "p": t_two_sided_p(t, n - 1), "diff": mean(d),
            "effect_d": mean(d) / sd if sd else 0.0, "n": [n]}


def pearson(x, y):
    n = len(x)
    mx, my = mean(x), mean(y)
    sxy = sum((a - mx) * (b - my) for a, b in zip(x, y))
    sxx, syy = sum((a - mx) ** 2 for a in x), sum((b - my) ** 2 for b in y)
    r = sxy / math.sqrt(sxx * syy) if sxx and syy else 0.0
    t = r * math.sqrt((n - 2) / max(1e-12, 1 - r * r))
    return {"test": "Pearson correlation", "r": r, "t": t, "df": n - 2, "p": t_two_sided_p(t, n - 2), "n": [n]}


def binom_two_sided(k, n, p0=0.5):
    """Exact two-sided binomial (sign) test: is k successes out of n consistent with p0?"""
    if n == 0:
        return 1.0
    pk = [math.comb(n, i) * p0 ** i * (1 - p0) ** (n - i) for i in range(n + 1)]
    return min(1.0, sum(q for q in pk if q <= pk[k] * (1 + 1e-7)))


RATIO = ("odds ratio", "risk ratio", "hazard ratio")   # pooled on the log scale


def random_effects(effects, ses):
    """DerSimonian-Laird random-effects pool. Returns pooled estimate, 95% CI, tau^2, Q and I^2 (%)."""
    k = len(effects)
    w = [1 / s ** 2 for s in ses]
    fixed = sum(wi * y for wi, y in zip(w, effects)) / sum(w)
    q = sum(wi * (y - fixed) ** 2 for wi, y in zip(w, effects))
    c = sum(w) - sum(wi ** 2 for wi in w) / sum(w)
    tau2 = max(0.0, (q - (k - 1)) / c) if c > 0 else 0.0
    ws = [1 / (s ** 2 + tau2) for s in ses]
    est = sum(wi * y for wi, y in zip(ws, effects)) / sum(ws)
    se = math.sqrt(1 / sum(ws))
    return {"k": k, "estimate": est, "se": se, "ci": [est - 1.96 * se, est + 1.96 * se], "tau2": tau2, "q": q,
            "i2": max(0.0, (q - (k - 1)) / q) * 100 if q > 0 else 0.0}


def pool(metric, rows):
    """rows: [{"id", "value", "lo", "hi"}] on the metric's own scale. Ratios pool on the log scale, correlations on
    Fisher's z; standard errors come from each study's 95% CI. Includes leave-one-out estimates."""
    if metric in RATIO:
        fwd, back = math.log, math.exp
    elif metric == "correlation":
        fwd, back = math.atanh, math.tanh
    else:
        fwd = back = lambda x: x
    ys = [fwd(r["value"]) for r in rows]
    ses = [(fwd(r["hi"]) - fwd(r["lo"])) / 3.92 for r in rows]
    res = random_effects(ys, ses)
    null = 1.0 if metric in RATIO else 0.0
    out = {"metric": metric, "k": res["k"], "estimate": back(res["estimate"]), "ci": [back(res["ci"][0]), back(res["ci"][1])],
           "i2": res["i2"], "tau2": res["tau2"], "null": null, "ids": [r["id"] for r in rows]}
    out["excludes_null"] = not (out["ci"][0] <= null <= out["ci"][1])
    if len(rows) >= 3:
        loo = []
        for i, r in enumerate(rows):
            x = random_effects(ys[:i] + ys[i + 1:], ses[:i] + ses[i + 1:])
            lo, hi = back(x["ci"][0]), back(x["ci"][1])
            loo.append({"without": r["id"], "estimate": back(x["estimate"]), "ci": [lo, hi], "excludes_null": not (lo <= null <= hi)})
        out["leave_one_out"] = loo
        out["robust"] = all(x["excludes_null"] == out["excludes_null"] for x in loo)
    return out
