#!/usr/bin/env python3
"""
ROAAS — активная система предотвращения выкатывания ВС за пределы ВПП.
Графический интерфейс (Tkinter + matplotlib) для расчёта и пакетного анализа.

Запуск:  python app.py
Расчётный самолёт — Ту-204.  Реализация по ВКР Степановой.
"""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk, messagebox

import matplotlib
matplotlib.use("TkAgg")
from matplotlib.backends.backend_tkagg import (
    FigureCanvasTkAgg,
    NavigationToolbar2Tk,
)
from matplotlib.figure import Figure

from roaas import Scenario, Status, evaluate, SURFACES
from roaas import analysis, physics as ph

# Цвета статусов (светофор).
STATUS_COLOR = {
    Status.NORMAL: "#2e7d32",
    Status.WARNING: "#f9a825",
    Status.CRITICAL: "#c62828",
}


# --------------------------------------------------------------------------- #
#  Вспомогательный виджет: подпись + поле ввода
# --------------------------------------------------------------------------- #
class Field:
    def __init__(self, parent, row, label, value, unit=""):
        ttk.Label(parent, text=label).grid(row=row, column=0, sticky="w", pady=2)
        self.var = tk.StringVar(value=str(value))
        ttk.Entry(parent, textvariable=self.var, width=10).grid(row=row, column=1, padx=4)
        if unit:
            ttk.Label(parent, text=unit).grid(row=row, column=2, sticky="w")

    def get(self) -> float:
        return float(self.var.get().replace(",", "."))


# --------------------------------------------------------------------------- #
#  Главное окно
# --------------------------------------------------------------------------- #
class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("ROAAS — система предотвращения выкатывания ВС за пределы ВПП (Ту-204)")
        self.geometry("1180x760")

        nb = ttk.Notebook(self)
        nb.pack(fill="both", expand=True)

        self.tab_scenario = ttk.Frame(nb)
        self.tab_matrix = ttk.Frame(nb)
        self.tab_sens = ttk.Frame(nb)
        self.tab_report = ttk.Frame(nb)
        nb.add(self.tab_scenario, text="Сценарий")
        nb.add(self.tab_matrix, text="Матрица сценариев")
        nb.add(self.tab_sens, text="Чувствительность")
        nb.add(self.tab_report, text="Отчёт / формулы")

        self._build_scenario_tab()
        self._build_matrix_tab()
        self._build_sensitivity_tab()
        self._build_report_tab()

        self.recalc()  # первичный расчёт

    # ------------------------------------------------------------------ #
    #  Сбор сценария из полей ввода
    # ------------------------------------------------------------------ #
    def build_scenario(self) -> Scenario:
        sc = Scenario()
        sc.aircraft.mass = self.f_mass.get()
        sc.runway.length = self.f_len.get()
        sc.runway.slope_deg = self.f_slope.get()
        sc.runway.surface = self.cb_surface.get()
        sc.atmosphere.temp_c = self.f_temp.get()
        sc.atmosphere.wind_kt = self.f_wind.get()
        sc.pilot_risk = self.f_pilot.get()
        sc.systems.flaps_config = self.f_kmech.get()
        sc.systems.brake_wear = self.f_brake.get()
        sc.systems.engines_ok = int(self.cb_eng.get())
        sc.systems.reverser_available = self.var_rev.get()
        sc.systems.spoilers = self.var_sp.get()
        return sc

    # ------------------------------------------------------------------ #
    #  Вкладка «Сценарий»
    # ------------------------------------------------------------------ #
    def _build_scenario_tab(self):
        left = ttk.LabelFrame(self.tab_scenario, text="Исходные данные")
        left.pack(side="left", fill="y", padx=8, pady=8)

        r = 0
        self.f_mass = Field(left, r, "Посадочная масса", 85000, "кг"); r += 1
        self.f_len = Field(left, r, "Длина ВПП", 2500, "м"); r += 1
        self.f_slope = Field(left, r, "Уклон ВПП", 0.0, "°"); r += 1

        ttk.Label(left, text="Покрытие").grid(row=r, column=0, sticky="w", pady=2)
        self.cb_surface = ttk.Combobox(left, values=list(SURFACES), width=12, state="readonly")
        self.cb_surface.set("Сухая"); self.cb_surface.grid(row=r, column=1, columnspan=2, sticky="w"); r += 1

        self.f_temp = Field(left, r, "Температура", 15, "°C"); r += 1
        self.f_wind = Field(left, r, "Ветер (+встр/−попут)", 0, "уз"); r += 1
        self.f_pilot = Field(left, r, "PilotRiskFactor", 5, "1..10"); r += 1
        self.f_kmech = Field(left, r, "k_мех (конфигурация)", 1.5, ""); r += 1
        self.f_brake = Field(left, r, "Износ тормозов k_i", 1.0, "0..1"); r += 1

        ttk.Label(left, text="Двигателей (реверс)").grid(row=r, column=0, sticky="w", pady=2)
        self.cb_eng = ttk.Combobox(left, values=["2", "1", "0"], width=6, state="readonly")
        self.cb_eng.set("2"); self.cb_eng.grid(row=r, column=1, sticky="w"); r += 1

        self.var_rev = tk.BooleanVar(value=True)
        ttk.Checkbutton(left, text="Реверс доступен", variable=self.var_rev).grid(
            row=r, column=0, columnspan=2, sticky="w"); r += 1
        self.var_sp = tk.BooleanVar(value=True)
        ttk.Checkbutton(left, text="Интерцепторы (спойлеры)", variable=self.var_sp).grid(
            row=r, column=0, columnspan=2, sticky="w"); r += 1

        ttk.Button(left, text="Рассчитать", command=self.recalc).grid(
            row=r, column=0, columnspan=3, sticky="ew", pady=10); r += 1

        # Светофор + ключевые числа
        self.status_lbl = tk.Label(left, text="—", font=("Arial", 13, "bold"),
                                   fg="white", bg="#555", pady=8)
        self.status_lbl.grid(row=r, column=0, columnspan=3, sticky="ew", pady=4); r += 1
        self.result_txt = tk.Text(left, width=34, height=12, font=("Consolas", 9))
        self.result_txt.grid(row=r, column=0, columnspan=3, sticky="ew")

        # График ВПП справа
        right = ttk.Frame(self.tab_scenario)
        right.pack(side="left", fill="both", expand=True, padx=4, pady=8)
        self.fig_sc = Figure(figsize=(7, 5), dpi=100)
        self.ax_sc = self.fig_sc.add_subplot(111)
        self.canvas_sc = FigureCanvasTkAgg(self.fig_sc, master=right)
        self.canvas_sc.get_tk_widget().pack(fill="both", expand=True)
        NavigationToolbar2Tk(self.canvas_sc, right)

    def recalc(self):
        try:
            sc = self.build_scenario()
            res = evaluate(sc)
        except Exception as e:  # noqa: BLE001
            messagebox.showerror("Ошибка ввода", str(e))
            return
        self._last_sc = sc

        # Светофор
        self.status_lbl.config(text=res.status.value, bg=STATUS_COLOR[res.status])

        # Числа
        nx = ph.mean_nx(sc)
        lines = [
            f"V посадочная   : {res.v_landing*1.944:6.0f} уз ({res.v_landing:.0f} м/с)",
            f"V путевая      : {res.v_ground*1.944:6.0f} уз",
            f"a_eff (касание): {res.a_eff_start:6.2f} м/с²",
            f"n_xср          : {nx:6.2f}",
            f"Точка касания  : {res.touchdown:6.0f} м",
            f"Доступно (ост.): {res.available:6.0f} м",
            f"D пробег (22)  : {res.d_req_prelim:6.0f} м",
            f"D потребная(6) : {res.d_req:6.0f} м",
            f"Запас          : {res.margin:6.0f} м ({res.margin_pct:.0f}%)",
            "",
            "Рекомендации:",
        ]
        lines += [f" • {t}" for t in res.recommendations]
        self.result_txt.delete("1.0", "end")
        self.result_txt.insert("1.0", "\n".join(lines))

        self._draw_runway(sc, res)
        self._update_report(sc, res)

    def _draw_runway(self, sc, res):
        ax = self.ax_sc
        ax.clear()
        L = sc.runway.length
        # Полоса
        ax.add_patch(plt_rect(0, -0.4, L, 0.8, "#cccccc", "#888888"))
        # Зона касания (TDZ ~ 900 м от порога)
        ax.add_patch(plt_rect(0, -0.4, min(900, L), 0.8, "#9fd29f", None, alpha=0.4))
        # Точка касания
        ax.plot([res.touchdown], [0], "v", color="#1565c0", markersize=14, zorder=5)
        ax.annotate("касание", (res.touchdown, 0.5), ha="center", color="#1565c0")
        # Потребная дистанция от точки касания
        end = res.touchdown + res.d_req
        color = STATUS_COLOR[res.status]
        ax.add_patch(plt_rect(res.touchdown, -0.25, res.d_req, 0.5, color, None, alpha=0.55))
        ax.annotate(f"D_потр = {res.d_req:.0f} м", (res.touchdown + res.d_req / 2, -0.75),
                    ha="center", color=color, fontweight="bold")
        # Линия конца ВПП
        ax.axvline(L, color="#c62828", lw=2)
        ax.annotate("конец ВПП", (L, 0.7), ha="right", color="#c62828")
        if end > L:
            ax.annotate("ВЫКАТЫВАНИЕ!", ((L + end) / 2, 0), color="#c62828",
                        fontweight="bold", ha="center")

        ax.set_xlim(-50, max(L, end) * 1.05)
        ax.set_ylim(-1.2, 1.2)
        ax.set_yticks([])
        ax.set_xlabel("дистанция от порога ВПП, м")
        ax.set_title(f"Профиль посадки — {res.status.value}", color=color, fontweight="bold")
        self.fig_sc.tight_layout()
        self.canvas_sc.draw()

    # ------------------------------------------------------------------ #
    #  Вкладка «Матрица сценариев»
    # ------------------------------------------------------------------ #
    def _build_matrix_tab(self):
        top = ttk.Frame(self.tab_matrix); top.pack(fill="x", padx=8, pady=6)
        ttk.Button(top, text="Построить матрицу (покрытие × ветер)",
                   command=self.draw_matrix).pack(side="left")
        ttk.Label(top, text="  Цвет — статус, число — запас, м").pack(side="left")

        self.fig_mx = Figure(figsize=(8, 5), dpi=100)
        self.ax_mx = self.fig_mx.add_subplot(111)
        self.canvas_mx = FigureCanvasTkAgg(self.fig_mx, master=self.tab_matrix)
        self.canvas_mx.get_tk_widget().pack(fill="both", expand=True)
        NavigationToolbar2Tk(self.canvas_mx, self.tab_matrix)

    def draw_matrix(self):
        sc = self.build_scenario()
        surfaces, winds, margins, statuses = analysis.margin_matrix(sc)
        ax = self.ax_mx
        ax.clear()
        cmap = matplotlib.colors.ListedColormap(
            [STATUS_COLOR[Status.NORMAL], STATUS_COLOR[Status.WARNING], STATUS_COLOR[Status.CRITICAL]]
        )
        ax.imshow(statuses, cmap=cmap, vmin=0, vmax=2, aspect="auto")
        ax.set_xticks(range(len(winds))); ax.set_xticklabels([f"{w:g}" for w in winds])
        ax.set_yticks(range(len(surfaces))); ax.set_yticklabels(surfaces)
        ax.set_xlabel("ветер, уз (+встречный / −попутный)")
        ax.set_ylabel("покрытие ВПП")
        ax.set_title("Запас безопасности по сценариям")
        for i in range(len(surfaces)):
            for j in range(len(winds)):
                ax.text(j, i, f"{margins[i, j]:.0f}", ha="center", va="center",
                        color="white", fontsize=8)
        self.fig_mx.tight_layout()
        self.canvas_mx.draw()

    # ------------------------------------------------------------------ #
    #  Вкладка «Чувствительность»
    # ------------------------------------------------------------------ #
    def _build_sensitivity_tab(self):
        ttk.Button(self.tab_sens, text="Построить кривые чувствительности",
                   command=self.draw_sensitivity).pack(anchor="w", padx=8, pady=6)
        self.fig_se = Figure(figsize=(9, 6), dpi=100)
        self.canvas_se = FigureCanvasTkAgg(self.fig_se, master=self.tab_sens)
        self.canvas_se.get_tk_widget().pack(fill="both", expand=True)
        NavigationToolbar2Tk(self.canvas_se, self.tab_sens)

    def draw_sensitivity(self):
        sc = self.build_scenario()
        fig = self.fig_se
        fig.clear()
        ax1, ax2, ax3, ax4 = (fig.add_subplot(2, 2, i) for i in (1, 2, 3, 4))

        mu, dr, av = analysis.sweep_mu(sc)
        ax1.plot(mu, dr, label="D потребная"); ax1.plot(mu, av, "--", label="доступно")
        ax1.set_xlabel("μ (коэф. сцепления)"); ax1.set_ylabel("дистанция, м")
        ax1.set_title("D_req от μ"); ax1.legend(fontsize=8); ax1.grid(alpha=0.3)

        w, dr, av = analysis.sweep_wind(sc)
        ax2.plot(w, dr, label="D потребная"); ax2.plot(w, av, "--", label="доступно")
        ax2.set_xlabel("ветер, уз"); ax2.set_title("D_req от ветра")
        ax2.legend(fontsize=8); ax2.grid(alpha=0.3)

        m, dr, av = analysis.sweep_mass(sc)
        ax3.plot(m / 1000, dr, label="D потребная"); ax3.plot(m / 1000, av, "--", label="доступно")
        ax3.set_xlabel("масса, т"); ax3.set_ylabel("дистанция, м")
        ax3.set_title("D_req от массы"); ax3.legend(fontsize=8); ax3.grid(alpha=0.3)

        mu, c, a = analysis.pilot_comparison(sc)
        ax4.plot(mu, c, label="осторожный (PRF=1)")
        ax4.plot(mu, a, label="агрессивный (PRF=10)")
        ax4.set_xlabel("μ"); ax4.set_title("Влияние стиля пилота")
        ax4.legend(fontsize=8); ax4.grid(alpha=0.3)

        fig.tight_layout()
        self.canvas_se.draw()

    # ------------------------------------------------------------------ #
    #  Вкладка «Отчёт / формулы»
    # ------------------------------------------------------------------ #
    def _build_report_tab(self):
        self.report_txt = tk.Text(self.tab_report, font=("Consolas", 10), wrap="word")
        self.report_txt.pack(fill="both", expand=True, padx=8, pady=8)

    def _update_report(self, sc, res):
        nx = ph.mean_nx(sc)
        txt = f"""ОТЧЁТ ПО СЦЕНАРИЮ ПОСАДКИ — {sc.aircraft.name}
{'='*64}
ИСХОДНЫЕ ДАННЫЕ
  Масса m .................. {sc.aircraft.mass:>10.0f} кг
  ВПП: длина / уклон ....... {sc.runway.length:>10.0f} м / {sc.runway.slope_deg:g}°
  Покрытие / μ ............. {sc.runway.surface} / {sc.runway.mu:.2f}
  Температура / ветер ...... {sc.atmosphere.temp_c:g} °C / {sc.atmosphere.wind_kt:g} уз
  PilotRiskFactor .......... {sc.pilot_risk:g}
  Реверс (k_rev) / спойлеры  {sc.systems.k_rev:g} / {sc.systems.spoilers}

РАСЧЁТ (формулы ВКР)
  (21) V_пос = √(2mg/(Cya·ρ·S)) ...... {res.v_landing:7.1f} м/с
       V путевая (− ветер) ........... {res.v_ground:7.1f} м/с
  (17) N = G − Ya  → разгрузка колёс подъёмной силой на высокой скорости
  (8)  a_eff в момент касания ........ {res.a_eff_start:7.2f} м/с²
  (22) D_req1 (пробег, n_xср={nx:.2f}) . {res.d_req_prelim:7.0f} м
  (12-14) точка касания .............. {res.touchdown:7.0f} м
  (24) L_remaining = L − D ........... {res.available:7.0f} м
  (7)  k_safety_pilot ................ {ph.k_safety_pilot(sc.pilot_risk):7.2f}
       k_safety (15%) ............... {ph.SAFETY_MARGIN:7.2f}
  (6)  D_req (с запасами) ............ {res.d_req:7.0f} м

ВЕРДИКТ: {res.status.value}
  Запас = доступно − D_req = {res.margin:.0f} м ({res.margin_pct:.0f}%)
  Условие безопасности (23/24): D_req {'<' if res.margin>=0 else '>'} L_remaining

РЕКОМЕНДАЦИИ ЭКИПАЖУ
""" + "\n".join(f"  • {t}" for t in res.recommendations)
        self.report_txt.delete("1.0", "end")
        self.report_txt.insert("1.0", txt)


# Небольшой помощник для прямоугольников matplotlib.
def plt_rect(x, y, w, h, facecolor, edgecolor, alpha=1.0):
    from matplotlib.patches import Rectangle
    return Rectangle((x, y), w, h, facecolor=facecolor, edgecolor=edgecolor,
                     alpha=alpha, linewidth=1.2)


if __name__ == "__main__":
    App().mainloop()
