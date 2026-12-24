"""Makes data.csv, the file that every team reads. GitHub runs it each morning: see .github/workflows/data.yml

One row for each day, tomorrow included:
- the weather at eight places, as it was forecast the day before (Open-Meteo);
- what happened that day with the electricity (Red Eléctrica). Today and tomorrow are empty, because nobody knows yet.

The old rows are in source/base.csv. The rest are downloaded again every day, so a day without a run leaves no gap.
"""
import datetime as dt
import time
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd
import requests

HERE = Path(__file__).parent
PLACES = {"galicia": (43.0, -7.8), "valladolid": (41.6, -4.7), "zaragoza": (41.6, -0.9), "navarra": (42.6, -2.0),
          "albacete": (39.0, -2.0), "cadiz": (36.6, -5.7), "sevilla": (37.4, -5.9), "toledo": (40.0, -3.9)}
WEATHER = {"wind": "wind_speed_10m", "sun": "shortwave_radiation", "temp": "temperature_2m"}   # km/h, W/m2 and °C
DECIMALS = {"wind": 1, "sun": 0, "temp": 1}
DAY = dt.timedelta(days=1)


def ask(url, waits, **params):
    """The answer of a public service. They are free and sometimes busy: waits says how many seconds to wait before each new try."""
    for wait in (*waits, None):
        try:
            r = requests.get(url, params=params, timeout=30)
            if r.ok:
                return r.json()
            problem = f"{r.status_code} {r.text[:100]}"
        except (requests.RequestException, ValueError) as e:
            problem = repr(e)[:200]
        if wait is None:
            raise RuntimeError(f"{url}: {problem}")
        print(f"{url}: {problem}. Again in {wait} s", flush=True)
        time.sleep(wait)


def ree(table, start, end, size=150, waits=()):
    """One table of Red Eléctrica: a column for each series and a row for each day; and the class of each series."""
    parts, kind, first = [], {}, start
    while first <= end:
        last = min(end, first + size * DAY)
        try:
            answer = ask(f"https://apidatos.ree.es/es/datos/{table}", waits, start_date=f"{first}T00:00", end_date=f"{last}T23:59", time_trunc="day")
        except RuntimeError as problem:
            if size == 30:
                raise
            print(f"{problem}. Now month by month", flush=True)
            return ree(table, start, end, 30, (5, 20, 60))       # many days at once are too much for it: month by month
        part = pd.DataFrame({s["type"]: {v["datetime"][:10]: v["value"] for v in s["attributes"]["values"]} for s in answer["included"]}).sort_index()
        parts.append(part[str(first):str(last)])                 # some series bring days that nobody asked for, half empty
        kind |= {s["type"]: s["attributes"].get("type") for s in answer["included"]}
        first = last + DAY
    return pd.concat(parts), kind


def electricity(start, end):
    """What happened each day: the seven columns that the teams predict."""
    made, kind = ree("generacion/estructura-generacion", start, end)
    demand, _ = ree("demanda/evolucion", start, end)
    co2, _ = ree("generacion/no-renovables-detalle-emisiones-CO2", start, end)
    total = made["Generación total"]
    out = pd.DataFrame({
        "renewable": 100 * made[[s for s in made if kind[s] == "Renovable"]].sum(axis=1) / total,   # % of what is generated
        "wind": made["Eólica"] / 1000, "solar": made["Solar fotovoltaica"] / 1000,                  # GWh
        "hydro": made["Hidráulica"] / 1000, "gas": made["Ciclo combinado"] / 1000,                  # GWh
        "demand": demand.iloc[:, 0] / 1000,                                                         # GWh
        "co2": 1000 * co2["Total tCO2 eq."] / total})   # kg for each MWh; the same table has this division, but it is wrong in the last days
    return out.round(1)


def forecasts(start, end, tomorrow=False):
    """The weather of each day at each place, as it was forecast the day before."""
    host, suffix = ("api", "") if tomorrow else ("previous-runs-api", "_previous_day1")
    lat, lon = (",".join(map(str, numbers)) for numbers in zip(*PLACES.values()))
    answers = ask(f"https://{host}.open-meteo.com/v1/forecast", (5, 20, 60, 60), latitude=lat, longitude=lon, start_date=str(start), end_date=str(end),
                  hourly=",".join(v + suffix for v in WEATHER.values()), timezone="Europe/Madrid")
    out = {}
    for place, answer in zip(PLACES, answers, strict=True):      # all the places at once, in the order in which we ask for them
        hours = answer["hourly"]
        days = pd.DataFrame(hours).groupby(lambda i: hours["time"][i][:10])
        for name, column in WEATHER.items():
            out[f"{name}_{place}"] = days[column + suffix].mean().round(DECIMALS[name])
    return pd.DataFrame(out)[[f"{name}_{place}" for name in WEATHER for place in PLACES]]


def main(today):
    base = pd.read_csv(HERE / "source" / "base.csv", index_col="date")
    start, clock = dt.date.fromisoformat(base.index[-1]) + DAY, time.time()
    weather = pd.concat([forecasts(start, today), forecasts(today + DAY, today + DAY, tomorrow=True)])
    print(f"The weather, from {start}: {time.time() - clock:.0f} s", flush=True)
    known = electricity(start, today - DAY)
    print(f"With the electricity: {time.time() - clock:.0f} s", flush=True)
    days = pd.concat([base, known.join(weather, how="right")[base.columns]])
    days.to_csv(HERE / "data.csv", index_label="date")
    print(f"data.csv: {len(days)} days, from {days.index[0]} to {days.index[-1]}; the last one with its electricity is {days['demand'].last_valid_index()}")


if __name__ == "__main__":
    main(dt.datetime.now(ZoneInfo("Europe/Madrid")).date())
