"""
Расчётное ядро: формулы из ВКР Степановой.

Модель пробега построена на уравнениях движения (16)–(19): нормальная
реакция опор N = G − Ya зависит от скорости (на высокой скорости подъёмная
сила разгружает колёса, поэтому торможение слабое до выпуска интерцепторов),
сопротивление и реверс также зависят от скорости.  Поэтому потребная
дистанция вычисляется численным интегрированием, а замкнутая форма (22)
используется как контрольная оценка через средний n_xср.

Модуль зависит только от стандартной библиотеки — это упрощает проверку
формул в tests/.
"""
from __future__ import annotations

import math

from .model import (
    G,
    R_AIR,
    DEG,
    Aircraft,
    Atmosphere,
    Runway,
    Scenario,
    Systems,
)

# Доля сохраняемой подъёмной силы на пробеге:
SPOILER_LIFT_FACTOR = 0.35     # интерцепторы выпущены — подъёмная сила сброшена
NO_SPOILER_LIFT_FACTOR = 0.90  # интерцепторы не выпущены — крыло продолжает нести


# --------------------------------------------------------------------------- #
#  Атмосфера
# --------------------------------------------------------------------------- #
def air_density(atm: Atmosphere) -> float:
    """Плотность воздуха ρ = p / (R·T), кг/м^3."""
    return atm.pressure_pa / (R_AIR * atm.temp_k)


# --------------------------------------------------------------------------- #
#  Коэффициент сцепления μ  (формулы 1–5)
# --------------------------------------------------------------------------- #
def mu_from_decel(a: float) -> float:
    """(1) μ ≈ a/g — по фактическому замедлению."""
    return a / G


def mu_with_slope(a: float, slope_deg: float) -> float:
    """(2) μ = a/g·cosθ − sinθ — с учётом уклона ВПП."""
    th = slope_deg * DEG
    return a / G * math.cos(th) - math.sin(th)


def mu_reverse_corrected(a: float, a_reverse: float) -> float:
    """(3) μ = (a − a_reverse)/g — коррекция на реверс тяги."""
    return (a - a_reverse) / G


def mu_antiskid(mu0: float, k: float, v: float) -> float:
    """(4) μ(V) = μ0·e^(−kV) — по данным антиюзовой системы."""
    return mu0 * math.exp(-k * v)


def mu_simplified(a_measured: float, f_rev: float, mass: float, slope_deg: float) -> float:
    """(5) μ = a/g − F_rev/(m·g) + sinθ — упрощённая бортовая оценка."""
    th = slope_deg * DEG
    return a_measured / G - f_rev / (mass * G) + math.sin(th)


# --------------------------------------------------------------------------- #
#  Аэродинамика и реакции опор (формулы 16–19)
# --------------------------------------------------------------------------- #
def _airspeed(v: float, atm: Atmosphere) -> float:
    """Истинная воздушная скорость: путевая + встречный ветер."""
    return v + atm.wind_ms


def cya_rollout(sc: Scenario) -> float:
    """Коэф. подъёмной силы на пробеге (с учётом сброса интерцепторами)."""
    factor = SPOILER_LIFT_FACTOR if sc.systems.spoilers else NO_SPOILER_LIFT_FACTOR
    return sc.aircraft.cya_landing * factor


def lift(v: float, sc: Scenario) -> float:
    """Ya = 0.5·ρ·Cya·S·V_air² — подъёмная сила на пробеге."""
    rho = air_density(sc.atmosphere)
    va = _airspeed(v, sc.atmosphere)
    return 0.5 * rho * cya_rollout(sc) * sc.aircraft.wing_area * va ** 2


def normal_load(v: float, sc: Scenario) -> float:
    """(17) N = G·cosθ − Ya — нормальная реакция опор (≥ 0)."""
    th = sc.runway.slope_deg * DEG
    weight_n = sc.aircraft.mass * G * math.cos(th)
    return max(0.0, weight_n - lift(v, sc))


# --------------------------------------------------------------------------- #
#  Силы (формулы 8–11)
# --------------------------------------------------------------------------- #
def f_brake(v: float, mu: float, sc: Scenario) -> float:
    """
    (9) F_brake = μ·N_тормозных·k_i·f(P,T).

    N_тормозных = load_main_fraction · N(v); на высокой скорости N мала
    из-за подъёмной силы, поэтому торможение нарастает по мере замедления.
    """
    n_braked = sc.aircraft.load_main_fraction * normal_load(v, sc)
    return mu * n_braked * sc.systems.brake_wear * sc.systems.f_pt


def f_reverse(v: float, sc: Scenario) -> float:
    """Сила реверса (с k_rev); отключается ниже скорости отключения реверса."""
    if v < sc.aircraft.v_rev_cutoff:
        return 0.0
    return sc.aircraft.reverse_force_max * sc.systems.k_rev


def f_drag(v: float, sc: Scenario) -> float:
    """(10) F_drag = 0.5·ρ·Cx·S·(V±V_wind)²·k_мех."""
    rho = air_density(sc.atmosphere)
    va = _airspeed(v, sc.atmosphere)
    return 0.5 * rho * sc.aircraft.cx_landing * sc.aircraft.wing_area * va ** 2 * sc.systems.flaps_config


def f_slope(sc: Scenario) -> float:
    """(11) F_slope = m·g·sinθ — положителен при уклоне вверх (помогает тормозить)."""
    return sc.aircraft.mass * G * math.sin(sc.runway.slope_deg * DEG)


def decel(v: float, mu: float, sc: Scenario) -> float:
    """
    (8)/(18) a = (F_brake + F_rev + F_drag + F_slope) / m — замедление при
    скорости v и коэффициенте сцепления mu.
    """
    total = (
        f_brake(v, mu, sc)
        + f_reverse(v, sc)
        + f_drag(v, sc)
        + f_slope(sc)
    )
    return total / sc.aircraft.mass


# Псевдоним для совместимости с прежним именем.
a_eff = decel


# --------------------------------------------------------------------------- #
#  Коэффициенты безопасности (формула 7)
# --------------------------------------------------------------------------- #
SAFETY_MARGIN = 1.15  # 15% запас по сцеплению/погоде (k_safety)


def k_safety_pilot(pilot_risk: float) -> float:
    """(7) k_safety_pilot = 1.1 + 0.1·(PilotRiskFactor/10)."""
    return 1.1 + 0.1 * (pilot_risk / 10.0)


# --------------------------------------------------------------------------- #
#  Скорости (формула 21)
# --------------------------------------------------------------------------- #
def landing_speed(sc: Scenario) -> float:
    """(21) V_пос = √(2·m·g / (Cya_пос·ρ·S)) — посадочная (воздушная) скорость."""
    rho = air_density(sc.atmosphere)
    ac = sc.aircraft
    return math.sqrt(2 * ac.mass * G / (ac.cya_landing * rho * ac.wing_area))


def ground_speed(sc: Scenario) -> float:
    """Путевая скорость в момент касания: V_gr = V_пос − встречный ветер."""
    return max(0.0, landing_speed(sc) - sc.atmosphere.wind_ms)


# --------------------------------------------------------------------------- #
#  Интегрирование пробега (формулы 16–20)
# --------------------------------------------------------------------------- #
def integrate_rollout(sc: Scenario, mu: float | None = None, dt: float = 0.05,
                      v0: float | None = None, v_end: float | None = None):
    """
    Численное интегрирование m·dV/dt = −(F_brake+F_rev+F_drag+F_slope)
    от v0 (по умолчанию — путевая скорость касания) до v_end (по умолчанию —
    скорость руления).

    Возвращает (t, v, a, x): списки времени, скорости, замедления, дистанции.
    """
    if mu is None:
        mu = sc.runway.mu
    v = ground_speed(sc) if v0 is None else v0
    v_stop = sc.aircraft.taxi_speed if v_end is None else v_end
    t = x = 0.0
    ts, vs, accs, xs = [0.0], [v], [decel(v, mu, sc)], [0.0]
    while v > v_stop and t < 300:
        a = decel(v, mu, sc)
        if a <= 1e-6:
            x = math.inf
            break
        v = max(v_stop, v - a * dt)
        x += v * dt
        t += dt
        ts.append(t)
        vs.append(v)
        accs.append(a)
        xs.append(x)
    return ts, vs, accs, xs


def braking_distance(sc: Scenario, mu: float | None = None,
                     v0: float | None = None) -> float:
    """Дистанция пробега от касания до скорости руления, м (интегрирование)."""
    _, _, _, xs = integrate_rollout(sc, mu=mu, v0=v0)
    return xs[-1]


def mean_nx(sc: Scenario, mu: float | None = None) -> float:
    """
    (22) Средний коэф. продольной перегрузки n_xср = V_gr² / (2·g·D_req1).

    Обратный пересчёт из проинтегрированной дистанции — для контроля и вывода.
    """
    v = ground_speed(sc)
    d = braking_distance(sc, mu=mu)
    if d <= 0 or math.isinf(d):
        return 0.0
    return v ** 2 / (2 * G * d)


# --------------------------------------------------------------------------- #
#  Потребные дистанции (формулы 6, 15, 22)
# --------------------------------------------------------------------------- #
def d_req_preliminary(sc: Scenario) -> float:
    """(22) Предварительная длина пробега D_req1 по прогнозному μ (воздушный этап)."""
    return braking_distance(sc, mu=sc.runway.mu)


def d_required(sc: Scenario, mu: float | None = None, v_gr: float | None = None) -> float:
    """
    (6)/(15) D_req = [V_gr·t_delay + D_пробег] · k_safety · k_safety_pilot.

    Потребная дистанция с учётом запаздывания ввода средств торможения и
    эксплуатационных запасов.  D_пробег — проинтегрированная дистанция пробега.
    """
    if mu is None:
        mu = sc.runway.mu
    v = ground_speed(sc) if v_gr is None else v_gr
    reaction = v * sc.aircraft.t_delay
    braking = braking_distance(sc, mu=mu, v0=v)
    if math.isinf(braking):
        return math.inf
    return (reaction + braking) * SAFETY_MARGIN * k_safety_pilot(sc.pilot_risk)


# --------------------------------------------------------------------------- #
#  Точка касания / зона приземления TDZ (формулы 12–14)
# --------------------------------------------------------------------------- #
def touchdown_distance(sc: Scenario, height_m: float, descent_time_s: float = 0.0) -> float:
    """
    (12–14) Дистанция от порога ВПП до точки касания.

    D = h/tan(θ) ± Δd + L_выравнивания,  где Δd = V_wind·t  (13).
    Попутный ветер (wind_ms<0) смещает точку касания вперёд.
    """
    th = sc.glide_deg * DEG
    d_glide = height_m / math.tan(th) if th > 0 else 0.0
    delta_d = -sc.atmosphere.wind_ms * descent_time_s
    return d_glide + delta_d + sc.flare_distance


def remaining_runway(sc: Scenario, touchdown_m: float) -> float:
    """(24) L_remaining = L_runway − D (остаток ВПП за точкой касания)."""
    return sc.runway.length - touchdown_m
