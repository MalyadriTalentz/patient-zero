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
