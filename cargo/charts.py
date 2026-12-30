"""Plot the CSV files produced by the route analysis."""

import csv
from datetime import date
from math import nan

import matplotlib

matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt

from .fetch import ROOT

TABLES = ROOT / "reports/tables"
CHARTS = ROOT / "reports/charts"
ROUTES = ("JFK-FRA", "LAX-NRT", "SFO-SIN", "ANC-HKG")
MONTHS = [date(2024 + i // 12, i % 12 + 1, 1) for i in range(30)]


def read(name):
    with (TABLES / f"{name}.csv").open() as stream:
        return list(csv.DictReader(stream))


def save(fig, name):
    fig.savefig(CHARTS / f"{name}.png", dpi=130)
    plt.close(fig)


def summary():
    rows = read("first_half")
    fig, axes = plt.subplots(1, 2, figsize=(10, 4), width_ratios=[3, 1], layout="constrained")
    # The freighter average is around 90 tons. Give it a separate scale.
    for ax, service in zip(axes, ("passenger", "freighter")):
        data = [r for r in rows if r["year"] in ("2025", "2026") and r["service"] == service]
        data.sort(key=lambda r: (ROUTES.index(r["route"]), r["year"]))
        for offset, key, label in [(-0.19, "sq_tpf", "SQ"), (0.19, "rival_tpf", "Other airlines")]:
            x = [i + offset for i in range(len(data))]
            bars = ax.bar(x, [float(r[key]) for r in data], width=0.38, label=label)
            ax.bar_label(bars, fmt="%.1f", padding=2, fontsize=9)
        for i in range(2, len(data), 2):
            ax.axvline(i - 0.5, color="0.75", linestyle="--", linewidth=0.8)
        ax.set_xticks(range(len(data)), [f"{r['route']}\n{r['year']}" for r in data], fontsize=9)
        ax.set_title(f"{service.capitalize()} group", fontsize=11)
        ax.margins(y=0.17)
    axes[0].set_ylabel("US short tons per flight")
    axes[0].legend(loc="upper right", ncols=2, fontsize=9)
    fig.suptitle("Average freight per flight, January to June")
    save(fig, "summary")


def monthly_line(ax, rows, key, label, style="-"):
    values = {r["period"]: float(r[key]) for r in rows if r[key]}
    # Keep a gap for missing months, including November 2025.
    ax.plot(MONTHS, [values.get(m.strftime("%Y%m"), nan) for m in MONTHS], style, label=label)
    ax.set_xticks(MONTHS[::6] + [MONTHS[-1]])
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %Y"))
    ax.tick_params(axis="x", labelsize=9)
    ax.grid(axis="y", alpha=0.25)


def routes():
    rows = read("monthly")
    for route in ROUTES:
        data = [r for r in rows if r["route"] == route]
        fig, ax = plt.subplots(figsize=(8, 3.8), layout="constrained")
        monthly_line(ax, data, "sq_tpf", "SQ")
        monthly_line(ax, data, "rival_tpf", "Other airlines", "--")
        ax.set(title=f"{route} monthly freight per flight", ylabel="US short tons per flight")
        ax.legend()
        save(fig, route.lower())


def services():
    rows = read("sq_service")
    fig, axes = plt.subplots(2, 1, figsize=(8, 5), sharex=True, layout="constrained")
    for ax, service in zip(axes, ("passenger", "freighter")):
        data = [r for r in rows if r["service"] == service]
        monthly_line(ax, data, "tons_per_flight", service)
        ax.set_title(f"{service.capitalize()} group", fontsize=11)
    fig.suptitle("SQ monthly freight per flight")
    fig.supylabel("US short tons per flight", fontsize=10)
    save(fig, "sq-service")


def passenger_example():
    rows = [r for r in read("carrier_months") if r["carrier"] == "UA" and r["route"] == "SFO-SIN"]
    fig, ax = plt.subplots(figsize=(8, 3.8), layout="constrained")
    monthly_line(ax, rows, "passenger_load_pct", "United")
    ax.set(title="United Airlines SFO-SIN", ylabel="Seat occupancy (%)", ylim=(60, 100))
    save(fig, "seat-occupancy")


def render():
    CHARTS.mkdir(parents=True, exist_ok=True)
    summary()
    routes()
    services()
    passenger_example()


if __name__ == "__main__":
    render()
