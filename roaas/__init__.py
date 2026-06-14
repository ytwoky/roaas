"""
ROAAS — активная система предотвращения выкатывания ВС за пределы ВПП.

Реализация расчётного ядра и пакетного анализа по ВКР Степановой
(расчётный самолёт — Ту-204).
"""
from .model import (
    Aircraft,
    Atmosphere,
    Runway,
    Scenario,
    Systems,
    SURFACES,
)
from .evaluate import EvalResult, Status, evaluate

__all__ = [
    "Aircraft",
    "Atmosphere",
    "Runway",
    "Scenario",
    "Systems",
    "SURFACES",
    "EvalResult",
    "Status",
    "evaluate",
]

__version__ = "1.0.0"
