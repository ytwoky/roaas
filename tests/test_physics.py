"""
Проверка расчётного ядра на контрольных значениях из пояснительной записки.

Запуск:  python -m pytest tests/ -q      (или)      python tests/test_physics.py
"""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from roaas import Scenario, evaluate
from roaas import physics as ph
from roaas.model import G


def approx(a, b, tol=1e-6):
    return abs(a - b) <= tol * max(1.0, abs(b))


def test_mu_from_decel():
    # Диплом: a = 3 м/с^2  ->  μ ≈ 0.3 (мокрая ВПП)
    assert approx(ph.mu_from_decel(3.0), 3.0 / G)
    assert abs(ph.mu_from_decel(3.0) - 0.3) < 0.01


def test_mu_with_slope_zero():
    # При нулевом уклоне (2) сводится к (1)
    assert approx(ph.mu_with_slope(3.0, 0.0), ph.mu_from_decel(3.0))


def test_mu_antiskid_monotonic():
    # μ(V) = μ0·e^(-kV) убывает по скорости и равна μ0 при V=0
    assert approx(ph.mu_antiskid(0.4, 0.01, 0.0), 0.4)
    assert ph.mu_antiskid(0.4, 0.01, 50) < ph.mu_antiskid(0.4, 0.01, 10)


def test_safety_pilot_bounds():
    # (7): осторожный -> 1.11, агрессивный -> 1.20
    assert approx(ph.k_safety_pilot(1), 1.11)
    assert approx(ph.k_safety_pilot(10), 1.20)


def test_landing_speed_reasonable():
    # Ту-204 на 85 т: V_пос порядка 60–75 м/с
    v = ph.landing_speed(Scenario())
    assert 55 < v < 80


def test_closed_form_at_constant_decel():
    """
    В режиме без аэродинамики (Cx=0, без подъёмной силы и реверса) замедление
    постоянно: a = μ·g·load_main_fraction.  Интегрирование на малом интервале
    скоростей должно совпасть с замкнутой формулой D = (v0²−v1²)/(2a).
    """
    sc = Scenario()
    sc.aircraft.cx_landing = 0.0
    sc.aircraft.cya_landing = 1e-9         # практически нет подъёмной силы -> N≈m·g
    sc.systems.reverser_available = False
    sc.runway.slope_deg = 0.0
    v0, v1 = 20.0, 15.0
    a = ph.decel(v0, sc.runway.mu, sc)
    _, _, _, xs = ph.integrate_rollout(sc, dt=0.005, v0=v0, v_end=v1)
    d_closed = (v0 ** 2 - v1 ** 2) / (2 * a)
    assert abs(xs[-1] - d_closed) / d_closed < 0.02


def test_lift_unloads_wheels_at_high_speed():
    """Сразу после касания подъёмная сила мала разгружает колёса: N(высокая V) < N(низкая V)."""
    sc = Scenario()
    v_td = ph.ground_speed(sc)
    assert ph.normal_load(v_td, sc) < ph.normal_load(sc.aircraft.taxi_speed, sc)


def test_spoilers_shorten_distance():
    """Выпуск интерцепторов (сброс подъёмной силы) уменьшает дистанцию пробега."""
    with_sp = Scenario(); with_sp.systems.spoilers = True
    no_sp = Scenario(); no_sp.systems.spoilers = False
    assert ph.braking_distance(with_sp) < ph.braking_distance(no_sp)


def test_worse_surface_increases_distance():
    dry = Scenario(); dry.runway.surface = "Сухая"
    ice = Scenario(); ice.runway.surface = "Лёд"
    assert evaluate(ice).d_req > evaluate(dry).d_req


def test_tailwind_worse_than_headwind():
    head = Scenario(); head.atmosphere.wind_kt = 10   # встречный
    tail = Scenario(); tail.atmosphere.wind_kt = -10  # попутный
    assert evaluate(tail).d_req > evaluate(head).d_req


def test_status_progression():
    # Короткая обледенелая ВПП -> критическое; длинная сухая -> норма
    good = Scenario(); good.runway.length = 3500; good.runway.surface = "Сухая"
    bad = Scenario(); bad.runway.length = 1500; bad.runway.surface = "Лёд"
    from roaas import Status
    assert evaluate(good).status is Status.NORMAL
    assert evaluate(bad).status is Status.CRITICAL


def _run_all():
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    failed = 0
    for fn in fns:
        try:
            fn()
            print(f"  ok   {fn.__name__}")
        except AssertionError as e:
            failed += 1
            print(f"  FAIL {fn.__name__}: {e}")
        except Exception as e:  # noqa: BLE001
            failed += 1
            print(f"  ERR  {fn.__name__}: {type(e).__name__}: {e}")
    print(f"\n{len(fns) - failed}/{len(fns)} тестов пройдено")
    return failed


if __name__ == "__main__":
    sys.exit(1 if _run_all() else 0)
