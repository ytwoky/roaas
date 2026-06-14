"""
Расчётное ядро верхнего уровня: прогон сценария через две фазы алгоритма
(воздушный этап и пробег) и формирование вердикта/предупреждений.

Соответствует блок-схеме рис.3.1 пояснительной записки.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum

from . import physics as ph
from .model import FT_TO_M, Scenario


class Status(Enum):
    """Состояние системы предупреждения (цветовая логика светофора)."""

    NORMAL = "НОРМА"
    WARNING = "ПРЕДУПРЕЖДЕНИЕ"
    CRITICAL = "КРИТИЧЕСКОЕ — уход на 2-й круг"


@dataclass
class EvalResult:
    """Результат расчёта сценария."""

    v_landing: float          # V_пос, м/с (формула 21)
    v_ground: float           # путевая скорость касания, м/с
    a_eff_start: float        # эффективное замедление в начале пробега, м/с^2
    touchdown: float          # точка касания от порога, м (формулы 12–14)
    available: float          # располагаемая дистанция за точкой касания, м
    d_req_prelim: float       # предварительная длина пробега D_req1, м (формула 22)
    d_req: float              # потребная дистанция D_req, м (формулы 6/15)
    margin: float             # запас = available − d_req, м
    status: Status
    recommendations: list[str] = field(default_factory=list)

    @property
    def margin_pct(self) -> float:
        """Запас в % от располагаемой дистанции."""
        if self.available <= 0:
            return -100.0
        return 100.0 * self.margin / self.available


# Высота пролёта порога ВПП (screen height) по умолчанию — 50 фт.
SCREEN_HEIGHT_FT = 50.0
# Доля располагаемой дистанции, ниже которой запас считается тревожным.
RESERVE_FRACTION = 0.10


def evaluate(sc: Scenario, screen_height_ft: float = SCREEN_HEIGHT_FT) -> EvalResult:
    """Полный расчёт сценария посадки и классификация по статусу."""
    v_land = ph.landing_speed(sc)
    v_gr = ph.ground_speed(sc)
    a0 = ph.a_eff(v_gr, sc.runway.mu, sc)

    # Воздушный этап: точка касания и располагаемая дистанция (12–14, 24).
    touchdown = ph.touchdown_distance(sc, screen_height_ft * FT_TO_M)
    available = ph.remaining_runway(sc, touchdown)

    # Дистанции (22) и (6)/(15).
    d_prelim = ph.d_req_preliminary(sc)
    d_req = ph.d_required(sc)
    margin = available - d_req

    status = _classify(margin, available, sc)
    recs = _recommendations(status, margin, sc)

    return EvalResult(
        v_landing=v_land,
        v_ground=v_gr,
        a_eff_start=a0,
        touchdown=touchdown,
        available=available,
        d_req_prelim=d_prelim,
        d_req=d_req,
        margin=margin,
        status=status,
        recommendations=recs,
    )


def _classify(margin: float, available: float, sc: Scenario) -> Status:
    reserve = RESERVE_FRACTION * sc.runway.length
    if margin < 0:
        return Status.CRITICAL
    if margin < reserve:
        return Status.WARNING
    return Status.NORMAL


def _recommendations(status: Status, margin: float, sc: Scenario) -> list[str]:
    """Рекомендации экипажу по п.10 алгоритма (с учётом стиля пилота)."""
    recs: list[str] = []
    if status is Status.NORMAL:
        recs.append("Посадка в пределах ВПП обеспечена. Запас в норме.")
        return recs

    aggressive = sc.pilot_risk >= 7
    if status is Status.WARNING:
        tone = "НЕМЕДЛЕННО усилить торможение!" if aggressive else "Рекомендуется усилить торможение."
        recs.append(tone)
        if sc.systems.k_rev > 0:
            recs.append("Не снижайте реверс!")
        if not sc.systems.spoilers:
            recs.append("Выпустить интерцепторы (спойлеры).")
    else:  # CRITICAL
        recs.append("УГРОЗА ВЫКАТЫВАНИЯ! Уход на 2-й круг / экстренное торможение.")
        recs.append("Автоматическое воздействие на тормозные устройства.")
        recs.append("Звуковое непрерывное + мигающая индикация.")
        if sc.systems.reverser_available:
            recs.append("Полный реверс, максимальное торможение, выпуск спойлеров.")
    return recs
