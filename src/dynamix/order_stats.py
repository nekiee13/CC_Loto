"""Sorted positions in a uniform sample drawn without replacement from 1..N."""

import math
from numbers import Integral, Real

import numpy as np


def _parameters(k, N, m):
    if any(isinstance(v, bool) or not isinstance(v, Integral) for v in (k, N, m)):
        raise ValueError("k, N and m must be integers")
    if not 1 <= k <= m <= N:
        raise ValueError("expected 1 <= k <= m <= N")
    return int(k), int(N), int(m)


def _counts(k, N, m):
    for x in range(k, N - m + k + 1):
        yield math.comb(x - 1, k - 1) * math.comb(N - x, m - k)


def pmf(k, N, m):
    """Return N probabilities as float64. Entry x-1 corresponds to ball x."""
    k, N, m = _parameters(k, N, m)
    total = math.comb(N, m)
    result = np.zeros(N)
    result[k - 1:N - m + k] = [count / total for count in _counts(k, N, m)]
    return result


def mean(k, N, m):
    """Return the unrounded expectation (squared-error point summary)."""
    k, N, m = _parameters(k, N, m)
    return k * (N + 1) / (m + 1)


def mode(k, N, m):
    """Return the lowest exact-hit maximizer, resolving ties on integer counts."""
    k, N, m = _parameters(k, N, m)
    offset, _ = max(enumerate(_counts(k, N, m)), key=lambda item: item[1])
    return k + offset


def quantile(k, N, m, q):
    """Smallest supported x with CDF(x) >= q, including the support endpoints."""
    k, N, m = _parameters(k, N, m)
    if isinstance(q, bool) or not isinstance(q, Real) or not 0 <= q <= 1:
        raise ValueError("q must be a probability in [0, 1]")
    if q == 1:
        return N - m + k
    total = math.comb(N, m)
    cumulative = 0
    for x, count in enumerate(_counts(k, N, m), k):
        cumulative += count
        if cumulative / total >= q:
            return x
