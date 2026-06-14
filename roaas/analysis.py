"""
Пакетный анализ сценариев: матрицы запаса безопасности и кривые
чувствительности потребной дистанции к ключевым факторам.

Все функции возвращают «сырые» числовые данные (списки / numpy-массивы),
не зависят от GUI и могут использоваться как из app.py, так и из скриптов
для пояснительной записки.
"""
from __future__ import annotations

import copy
from typing import Callable

import numpy as np

from . import physics as ph
from .evaluate import Status, evaluate
from .model import SURFACES, Scenario


def _with(sc: Scenario, mutate: Callable[[Scenario], None]) -> Scenario:
    """Глубокая копия сценария с применённым изменением."""
    s = copy.deepcopy(sc)
    mutate(s)
    return s


# --------------------------------------------------------------------------- #
#  Матрица «покрытие × ветер»
# --------------------------------------------------------------------------- #
def margin_matrix(
    base: Scenario,
    surfaces: list[str] | None = None,
    winds_kt: list[float] | None = None,
) -> tuple[list[str], list[float], np.ndarray, np.ndarray]:
    """
    Возвращает (surfaces, winds, margins, statuses).

    margins[i, j]  — запас (м) для покрытия i и ветра j;
    statuses[i, j] — код статуса (0=НОРМА, 1=ПРЕДУПР., 2=КРИТИЧЕСКОЕ).
    """
    surfaces = surfaces or list(SURFACES.keys())
    winds_kt = winds_kt if winds_kt is not None else list(range(-15, 16, 3))
    margins = np.zeros((len(surfaces), len(winds_kt)))
    statuses = np.zeros((len(surfaces), len(winds_kt)), dtype=int)
    code = {Status.NORMAL: 0, Status.WARNING: 1, Status.CRITICAL: 2}
    for i, surf in enumerate(surfaces):
        for j, w in enumerate(winds_kt):
            s = _with(base, lambda x, surf=surf, w=w: (
                setattr(x.runway, "surface", surf),
                setattr(x.runway, "mu_override", None),
                setattr(x.atmosphere, "wind_kt", w),
            ))
            r = evaluate(s)
            margins[i, j] = r.margin
            statuses[i, j] = code[r.status]
    return surfaces, list(winds_kt), margins, statuses


# --------------------------------------------------------------------------- #
#  Кривые чувствительности
# --------------------------------------------------------------------------- #
def sweep_mu(base: Scenario, mu_min=0.05, mu_max=0.6, n=60):
    """Зависимость D_req и располагаемой дистанции от μ."""
    mus = np.linspace(mu_min, mu_max, n)
    d_req, avail = [], []
    for mu in mus:
        s = _with(base, lambda x, mu=mu: setattr(x.runway, "mu_override", float(mu)))
        r = evaluate(s)
        d_req.append(r.d_req)
        avail.append(r.available)
    return mus, np.array(d_req), np.array(avail)


def sweep_wind(base: Scenario, w_min=-15, w_max=15, n=61):
    """Зависимость D_req от ветра (+ встречный, − попутный)."""
    winds = np.linspace(w_min, w_max, n)
    d_req, avail = [], []
    for w in winds:
        s = _with(base, lambda x, w=w: setattr(x.atmosphere, "wind_kt", float(w)))
        r = evaluate(s)
        d_req.append(r.d_req)
        avail.append(r.available)
    return winds, np.array(d_req), np.array(avail)


def sweep_mass(base: Scenario, m_min=60_000, m_max=100_000, n=41):
    """Зависимость D_req от посадочной массы."""
    masses = np.linspace(m_min, m_max, n)
    d_req, avail = [], []
    for m in masses:
        s = _with(base, lambda x, m=m: setattr(x.aircraft, "mass", float(m)))
        r = evaluate(s)
        d_req.append(r.d_req)
        avail.append(r.available)
    return masses, np.array(d_req), np.array(avail)


def pilot_comparison(base: Scenario, mu_min=0.05, mu_max=0.6, n=60):
    """D_req для осторожного (PRF=1) и агрессивного (PRF=10) пилота по μ."""
    mus = np.linspace(mu_min, mu_max, n)
    cautious, aggressive = [], []
    for mu in mus:
        sc1 = _with(base, lambda x, mu=mu: (
            setattr(x.runway, "mu_override", float(mu)),
            setattr(x, "pilot_risk", 1.0),
        ))
        sc2 = _with(base, lambda x, mu=mu: (
            setattr(x.runway, "mu_override", float(mu)),
            setattr(x, "pilot_risk", 10.0),
        ))
        cautious.append(evaluate(sc1).d_req)
        aggressive.append(evaluate(sc2).d_req)
    return mus, np.array(cautious), np.array(aggressive)
