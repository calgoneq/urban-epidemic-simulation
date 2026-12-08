from pathlib import Path

import pandas as pd
import pytest

from src import charts
from src.config import SimulationConfig
from src.model import EpidemicModel
from src.results import save_results

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def history() -> pd.DataFrame:
    return EpidemicModel(SimulationConfig(population=60, days=3, seed=3, transmission_probability=0.3)).run()


def test_validate_accepts_model_output(history):
    frame = charts.validate_metrics(history)
    assert frame["hour"].tolist() == list(range(3 * 24 + 1))


def test_validate_rejects_missing_column(history):
    with pytest.raises(ValueError, match="new_infections"):
        charts.validate_metrics(history.drop(columns="new_infections"))


def test_validate_rejects_gap_in_hours(history):
    with pytest.raises(ValueError, match="hour"):
        charts.validate_metrics(history.drop(index=5))


def test_validate_sorts_shuffled_rows(history):
    shuffled = history.sample(frac=1, random_state=0)
    assert charts.validate_metrics(shuffled)["hour"].tolist() == history["hour"].tolist()


def test_daily_view_takes_end_of_day_states_and_sums_new_infections():
    hours = range(49)
    frame = pd.DataFrame({
        "hour": hours,
        "day": [hour / 24 for hour in hours],
        "S": [10 - min(hour, 5) for hour in hours],
        "E": [min(hour, 5) for hour in hours],
        "I": [0] * 49,
        "R": [0] * 49,
        "new_infections": [0] + [1 if hour <= 5 else 0 for hour in hours[1:]],
        "cumulative_infections": [min(hour, 5) for hour in hours],
        "policy_name": ["none"] * 49,
        "policy_contact_multiplier": [1.0] * 25 + [0.5] * 24,
        "mean_behavior_contact_multiplier": [1.0] * 49,
    })
    daily = charts.daily_view(charts.validate_metrics(frame))
    assert daily["day"].tolist() == [0, 1, 2]
    assert daily["end_hour"].tolist() == [0, 24, 48]
    # Hour 0 is the initial row; day 1 covers hours 1..24.
    assert daily["new_infections"].tolist() == [0, 5, 0]
    assert daily["S"].tolist() == [10, 5, 5]
    assert daily["policy_contact_multiplier"].tolist() == [1.0, 1.0, 0.5]


def test_daily_view_matches_hourly_totals(history):
    daily = charts.daily_view(history)
    assert daily["new_infections"].sum() == history["new_infections"].sum()
    assert daily.iloc[-1][list(charts.STATES)].tolist() == history.iloc[-1][list(charts.STATES)].tolist()
    assert len(daily) == 4


def test_daily_view_keeps_trailing_partial_day(history):
    partial = history[history["hour"] <= 30]
    daily = charts.daily_view(partial)
    assert daily["end_hour"].tolist() == [0, 24, 30]


def test_summary_metrics(history):
    summary = charts.summary_metrics(history)
    assert summary["population"] == 60
    assert summary["simulated_days"] == 3
    assert summary["peak_infectious"] == history["I"].max()
    assert summary["attack_rate"] == history.iloc[-1]["cumulative_infections"] / 60


def test_optional_columns_are_not_plotted(history):
    trimmed = history[list(charts.REQUIRED_COLUMNS)]
    assert charts.available_multipliers(trimmed) == []
    assert charts.multipliers_figure(trimmed, daily=False) is None
    assert charts.daily_view(trimmed).columns.tolist() == ["day", "end_hour", *charts.STATES, "new_infections", "cumulative_infections"]


@pytest.mark.parametrize("daily", [True, False])
def test_figures_render(history, daily):
    view = charts.daily_view(history) if daily else history
    for figure in (
        charts.seir_figure(view, daily=daily),
        charts.new_infections_figure(view, daily=daily),
        charts.cumulative_figure(view, daily=daily),
        charts.multipliers_figure(view, daily=daily),
    ):
        assert charts.figure_png(figure).startswith(b"\x89PNG")


def test_load_and_list_saved_runs(history, tmp_path):
    config = SimulationConfig(population=60, days=3, seed=3, transmission_probability=0.3)
    output = save_results(history, config, tmp_path, 0.0, plot=False)
    assert charts.list_runs(tmp_path) == [output]
    assert charts.list_runs(tmp_path / "missing") == []
    loaded = charts.load_metrics(output / "metrics.csv")
    pd.testing.assert_frame_equal(loaded, history, check_dtype=False)
    assert charts.load_metrics((output / "metrics.csv").read_bytes()).equals(loaded)
    assert charts.read_json(output / "config.json")["seed"] == 3


def test_load_rejects_non_csv():
    with pytest.raises(ValueError):
        charts.load_metrics(b"")


def test_app_runs_simulation_and_resets():
    from streamlit.testing.v1 import AppTest

    app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=60)
    app.run()
    assert not app.exception
    app.sidebar.radio(key="source").set_value("Nowa symulacja").run()
    assert not app.exception
    days = next(widget for widget in app.sidebar.number_input if widget.label == "Liczba dni")
    days.set_value(2)
    population = next(widget for widget in app.sidebar.number_input if widget.label == "Populacja")
    population.set_value(50)
    app.sidebar.button[1].click().run()  # [0] is Reset, [1] the form submit button
    assert not app.exception
    assert "sim_history" in app.session_state
    assert app.session_state["sim_history"]["hour"].iloc[-1] == 48
    assert [metric.value for metric in app.metric][:2] == ["50", "2"]

    app.radio(key="resolution").set_value("Godzinowa").run()
    assert not app.exception
    assert "sim_history" in app.session_state  # changing a control does not rerun or drop the run

    app.sidebar.button[0].click().run()
    assert not app.exception
    assert "sim_history" not in app.session_state
