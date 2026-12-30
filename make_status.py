"""Makes STATUS.md, the table with the services of all the teams. GitHub runs it every evening: see .github/workflows/status.yml

The teams say where they are in an issue of this repository, with the form "Our team" (teams.csv is a copy of that). Every evening
we write down what each one says about tomorrow (snapshots.csv), and the errors come from there: a prediction that was not in the
repository the evening before does not count, and changing it later is useless."""
import datetime as dt
import io
import os
import re
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd
import requests

HERE = Path(__file__).parent
FIRST, LAST = "2027-05-03", "2027-05-23"                           # the days that count
UNITS = {"renewable": "%", "wind": "GWh", "solar": "GWh", "hydro": "GWh", "gas": "GWh", "demand": "GWh", "co2": "kg"}
API, TOKEN = os.environ.get("GITHUB_API_URL", "https://api.github.com"), os.environ.get("GITHUB_TOKEN")
OURS = os.environ.get("GITHUB_REPOSITORY", "ceferra/edm-energy-data")
clean = lambda text: re.sub(r"[^\w .-]", "", str(text))[:24]       # what comes from other repositories is only text


def github(path, kind="application/vnd.github+json", **params):
    r = requests.get(f"{API}/repos/{path}", params=params, timeout=30, headers={"Accept": kind} | ({"Authorization": f"Bearer {TOKEN}"} if TOKEN else {}))
    r.raise_for_status()
    return r


def find_teams():
    """One row for each team. If there are two issues of the same team, the first one counts: they can edit it."""
    path, found = HERE / "teams.csv", {}
    try:
        for issue in github(f"{OURS}/issues", state="all", direction="asc", per_page=100).json():
            said = dict(re.findall(r"### (Team|Predicts|Repository|Page)\s+(\S+)", issue["body"] or ""))
            team, predicts = said.get("Team", ""), said.get("Predicts")
            repository = re.fullmatch(r"(?:https://github\.com/)?([\w.-]+/[\w.-]+?)(?:\.git)?/?", said.get("Repository", ""))
            page = re.match(r"https?://[\w.:-]+", said.get("Page", ""))
            if team.isdigit() and predicts in UNITS and repository and page:
                found.setdefault(int(team), (predicts, repository[1], page[0]))
        pd.DataFrame([(t, *found[t]) for t in sorted(found)], columns=["team", "predicts", "repository", "page"]).to_csv(path, index=False)
    except requests.RequestException as problem:
        print("We cannot read the issues, so we use the list of the last time:", type(problem).__name__)
    return pd.read_csv(path, dtype=str)


def prediction(repository, day):
    """What the repository of a team says about one day: the value and the model, or nothing."""
    try:
        text = github(f"{repository}/contents/predictions.csv", "application/vnd.github.raw+json").text
        table = pd.read_csv(io.StringIO(text[:100000]), dtype=str)
        row = table[table["date"] == day].iloc[-1]
        value = float(row["value"])
        return (round(value, 2), clean(row["model"])) if abs(value) < 1e6 else (None, "")
    except (requests.RequestException, LookupError, ValueError):
        return None, ""


def service(page):
    """The model that the service says it has, or nothing if it does not answer. The free computers sleep: they need a while."""
    end = time.time() + float(os.environ.get("PATIENCE", 180))
    while time.time() < end:
        try:
            r = requests.get(page + "/health", timeout=60)
            if r.ok:
                return clean(r.json()["model"])
        except (requests.RequestException, LookupError, ValueError, TypeError):
            pass
        time.sleep(5)
    return ""


def lines(teams, seen, days, tomorrow):
    """One line for each team. The errors are of the days that we have written down and whose result is known."""
    counted = seen[seen["day"].between(FIRST, LAST)]
    asked = counted["day"].nunique()
    for team in teams.itertuples():
        mine, unit = counted[counted["team"] == team.team].set_index("day"), UNITS[team.predicts]
        real, last = days[team.predicts], days[team.predicts].ffill().shift(2)
        said = mine["value"].dropna()
        known = [d for d in said.index if d in days.index and pd.notna(real[d])]
        error, simple = ((p[known] - real[known]).abs().mean() for p in (said, last))
        tonight = seen[(seen["day"] == tomorrow) & (seen["team"] == team.team)].iloc[-1]
        yield " | ".join([f"| {team.team}", team.predicts, f"{tonight['value']:.1f} {unit}" if pd.notna(tonight["value"]) else "—", f"{len(said)} of {asked}",
                          *([f"{error:.1f} {unit}", f"{simple:.1f} {unit}"] if known else ["", ""]), f"{(mine['service'] != '').sum()} of {asked}", tonight["service"] or "—",
                          f"[code](https://github.com/{team.repository}) · [page]({team.page}) |"])


def main(evening):
    tomorrow, teams, path = str(evening + dt.timedelta(days=1)), find_teams(), HERE / "snapshots.csv"
    if teams.empty:
        return print("There are no teams yet")
    seen = pd.read_csv(path, dtype={"team": str, "value": float, "model": str, "service": str}, keep_default_na=False, na_values={"value": [""]})
    with ThreadPoolExecutor(10) as pool:
        said, alive = list(pool.map(lambda r: prediction(r, tomorrow), teams["repository"])), list(pool.map(service, teams["page"]))
    new = pd.DataFrame({"day": tomorrow, "team": teams["team"], "value": pd.Series([v for v, _ in said], dtype=float), "model": [m for _, m in said], "service": alive})
    before = seen[seen["day"] == tomorrow].set_index("team")       # if this is the second round of the evening, what we already had stays
    for i, team in enumerate(new["team"]):
        if team in before.index:
            if pd.isna(new.at[i, "value"]):
                new.loc[i, ["value", "model"]] = before.loc[team, ["value", "model"]].tolist()
            new.at[i, "service"] = new.at[i, "service"] or before.at[team, "service"]
    seen = pd.concat([seen[seen["day"] != tomorrow], new], ignore_index=True) if len(seen) else new
    seen.to_csv(path, index=False)
    text = ["# How are the services?", "", f"Evening of {evening:%d %B %Y}. We count the predictions from {dt.date.fromisoformat(FIRST):%d %B} to {dt.date.fromisoformat(LAST):%d %B}. "
            "The error is the average of the days that we already know and, next to it, what it would be to repeat the last known value.", "",
            "| Team | Predicts | Tomorrow | Days in time | Error | Repeating | The page answers | Model | |", "|---|---|---|---|---|---|---|---|---|",
            *lines(teams, seen, pd.read_csv(HERE / "data.csv", index_col="date"), tomorrow), "",
            "Your team is not here? In *Issues*, *New issue*, fill in the form *Our team*, or edit yours if an address is wrong."]
    (HERE / "STATUS.md").write_text("\n".join(text) + "\n", encoding="utf-8")
    print(f"{tomorrow}: {new['value'].notna().sum()} predictions of {len(teams)} teams, {(new['service'] != '').sum()} pages answer")


if __name__ == "__main__":
    today = os.environ.get("TODAY")
    # until noon it is still the evening before: GitHub is sometimes many hours late
    main(dt.date.fromisoformat(today) if today else (dt.datetime.now(ZoneInfo("Europe/Madrid")) - dt.timedelta(hours=12)).date())
