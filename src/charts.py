"""Read, aggregate and plot simulation metrics for the dashboard.

No epidemiological logic belongs here: this module only interprets the
``metrics.csv`` format described in docs/INTERFACES.md.
"""

from io import BytesIO, StringIO
import json
from pathlib import Path

import pandas as pd

STATES = ("S", "E", "I", "R")
REQUIRED_COLUMNS = ("hour", "day", *STATES, "new_infections", "cumulative_infections")
MULTIPLIER_COLUMNS = ("policy_contact_multiplier", "mean_behavior_contact_multiplier")
STATE_LABELS = {
    "S": "S — podatni",
    "E": "E — zakażeni, niezakaźni",
    "I": "I — zakaźni",
    "R": "R — ozdrowiali",
}
STATE_COLORS = {"S": "#3673a5", "E": "#e3a526", "I": "#d34f4f", "R": "#418a67"}
MULTIPLIER_LABELS = {
    "policy_contact_multiplier": "Mnożnik kontaktów polityki",
    "mean_behavior_contact_multiplier": "Średni mnożnik kontaktów zachowań",
}


def validate_metrics(history: pd.DataFrame) -> pd.DataFrame:
    """Check the hourly format and return a copy sorted by hour."""
    missing = [column for column in REQUIRED_COLUMNS if column not in history.columns]
    if missing:
        raise ValueError(f"Brak wymaganych kolumn: {', '.join(missing)}.")
    if history.empty:
        raise ValueError("Plik nie zawiera żadnego wiersza.")
    frame = history.sort_values("hour").reset_index(drop=True)
    for column in ("hour", *STATES, "new_infections", "cumulative_infections"):
        if not pd.api.types.is_integer_dtype(frame[column]):
            raise ValueError(f"Kolumna {column} musi zawierać liczby całkowite.")
    hours = frame["hour"].tolist()
    if hours != list(range(len(hours))):
        raise ValueError("Kolumna hour musi zaczynać się od 0 i rosnąć co 1 bez przerw.")
    population = frame[list(STATES)].sum(axis=1)
    if population.nunique() != 1:
        raise ValueError("Suma S+E+I+R musi być stała we wszystkich wierszach.")
    return frame


def load_metrics(source: str | Path | bytes) -> pd.DataFrame:
    """Load ``metrics.csv`` from a path or from uploaded bytes."""
    if isinstance(source, bytes):
        source = StringIO(source.decode("utf-8-sig"))
    try:
        frame = pd.read_csv(source)
    except (pd.errors.ParserError, pd.errors.EmptyDataError, UnicodeDecodeError) as error:
        raise ValueError(f"Nie można odczytać pliku CSV: {error}") from error
    return validate_metrics(frame)


def population(history: pd.DataFrame) -> int:
    return int(history.loc[0, list(STATES)].sum())


def daily_view(history: pd.DataFrame) -> pd.DataFrame:
    """Aggregate hourly rows to days.

    Day ``d`` covers hours ``(24(d-1), 24d]``: S/E/I/R and cumulative values are
    taken at the end of the day, new infections are summed over the day's hours.
    Day 0 is the initial row. A trailing partial day ends at the last row.
    """
    frame = history.copy()
    frame["day_index"] = (frame["hour"] + 23) // 24
    aggregations = {
        "hour": "last",
        **{state: "last" for state in STATES},
        "new_infections": "sum",
        "cumulative_infections": "last",
    }
    if "policy_name" in frame.columns:
        aggregations["policy_name"] = "last"
    for column in MULTIPLIER_COLUMNS:
        if column in frame.columns:
            aggregations[column] = "mean"
    daily = frame.groupby("day_index", sort=True).agg(aggregations).reset_index()
    daily = daily.rename(columns={"day_index": "day", "hour": "end_hour"})
    return daily


def summary_metrics(history: pd.DataFrame) -> dict:
    """Key numbers shown as dashboard tiles."""
    total = population(history)
    peak = history.loc[history["I"].idxmax()]
    final = history.iloc[-1]
    cumulative = int(final["cumulative_infections"])
    return {
        "population": total,
        "simulated_days": float(final["hour"]) / 24,
        "peak_infectious": int(peak["I"]),
        "peak_day": float(peak["hour"]) / 24,
        "cumulative_infections": cumulative,
        "new_infections": int(history["new_infections"].sum()),
        "attack_rate": cumulative / total,
        "final_states": {state: int(final[state]) for state in STATES},
    }


def available_multipliers(history: pd.DataFrame) -> list[str]:
    return [column for column in MULTIPLIER_COLUMNS if column in history.columns]


def list_runs(root: Path) -> list[Path]:
    """Run directories containing ``metrics.csv``, newest first."""
    if not root.is_dir():
        return []
    runs = [path for path in root.rglob("metrics.csv") if path.is_file()]
    return sorted((path.parent for path in runs), key=lambda path: path.name, reverse=True)


def read_json(path: Path) -> dict | None:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _figure():
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure

    figure = Figure(figsize=(10, 4.5), layout="constrained")
    FigureCanvasAgg(figure)
    return figure, figure.subplots()


def _x(frame: pd.DataFrame, daily: bool) -> pd.Series:
    return frame["day"] if daily else frame["hour"] / 24


def seir_figure(frame: pd.DataFrame, *, daily: bool, states: tuple[str, ...] = STATES):
    figure, axes = _figure()
    for state in states:
        axes.plot(_x(frame, daily), frame[state], label=STATE_LABELS[state], color=STATE_COLORS[state], linewidth=2)
    title = "Stany S/E/I/R na koniec dnia" if daily else "Stany S/E/I/R na granicy godziny"
    axes.set(title=title, xlabel="Dzień symulacji", ylabel="Liczba osób")
    axes.set_ylim(bottom=0)
    axes.grid(alpha=0.2)
    axes.legend(frameon=False)
    return figure


def new_infections_figure(frame: pd.DataFrame, *, daily: bool):
    figure, axes = _figure()
    if daily:
        rows = frame[frame["day"] > 0]
        axes.bar(rows["day"], rows["new_infections"], width=0.8, color=STATE_COLORS["E"])
        axes.set(title="Nowe zakażenia S → E na dzień", ylabel="Nowe zakażenia / dzień")
    else:
        rows = frame[frame["hour"] > 0]
        axes.plot(rows["hour"] / 24, rows["new_infections"], color=STATE_COLORS["E"], linewidth=1)
        axes.set(title="Nowe zakażenia S → E na godzinę", ylabel="Nowe zakażenia / godzinę")
    axes.set_xlabel("Dzień symulacji")
    axes.set_ylim(bottom=0)
    axes.grid(alpha=0.2)
    return figure


def cumulative_figure(frame: pd.DataFrame, *, daily: bool):
    figure, axes = _figure()
    axes.plot(_x(frame, daily), frame["cumulative_infections"], color=STATE_COLORS["I"], linewidth=2)
    axes.set(title="Łączna liczba zakażonych (z początkowymi E/I)", xlabel="Dzień symulacji", ylabel="Liczba osób")
    axes.set_ylim(bottom=0)
    axes.grid(alpha=0.2)
    return figure


def multipliers_figure(frame: pd.DataFrame, *, daily: bool):
    columns = available_multipliers(frame)
    if not columns:
        return None
    figure, axes = _figure()
    for column in columns:
        axes.step(_x(frame, daily), frame[column], where="post", label=MULTIPLIER_LABELS[column], linewidth=2)
    suffix = " (średnia dzienna)" if daily else ""
    axes.set(title=f"Aktywne mnożniki kontaktów{suffix}", xlabel="Dzień symulacji", ylabel="Mnożnik")
    axes.set_ylim(bottom=0)
    axes.grid(alpha=0.2)
    axes.legend(frameon=False)
    return figure


def figure_png(figure) -> bytes:
    buffer = BytesIO()
    figure.savefig(buffer, format="png", dpi=160)
    return buffer.getvalue()
