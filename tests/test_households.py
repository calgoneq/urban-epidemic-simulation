from dataclasses import replace
from pathlib import Path

import pandas as pd
import pytest

from src.city import CityConfig, SyntheticCity
from src.cli import main
from src.config import SimulationConfig
from src.contracts import BehaviorDecision, PolicyRules
from src.mobility import ScheduleConfig
from src.model import EpidemicModel


class RefuseOrder:
    def decide(self, agent, rules, public_risk, rng):
        return BehaviorDecision(follows_stay_home=False)


class CloseActivities:
    def decide(self, metrics, day):
        return PolicyRules(close_workplaces=True, close_schools=True)


def workers():
    schedule = ScheduleConfig(work_start_hours=(8,), leisure_probability_weekday=0)
    return SyntheticCity(CityConfig(child_fraction=0, worker_fraction=1,
                                     household_size_weights=(0, 1), schedule=schedule))


def scenario(**changes):
    cfg = SimulationConfig(population=4, initial_infected=1, days=1, transmission_probability=0,
                           isolate_detected=True, detection_probability=1,
                           detection_delay_hours=8, infectious_hours=12,
                           household_quarantine_hours=2)
    return replace(cfg, **changes)


def test_detection_isolates_only_the_case_and_quarantines_only_housemates():
    city = workers()
    model = EpidemicModel(scenario(), city=city)
    for _ in range(8):
        model.step()
    case = next(agent for agent in model.agents if agent.detected_since == 8)
    home = city.resident(case.unique_id).home
    model.step()
    for agent in model.agents:
        resident = city.resident(agent.unique_id)
        assert agent.location_id == (home if resident.home == home else resident.workplace)
    days = model.run().set_index("hour")
    assert days.isolation_orders.tolist() == [0] * 9 + [1] * 4 + [0] * 12
    assert days.quarantine_orders.tolist() == [0] * 9 + [1] * 2 + [0] * 14
    assert days.lost_activity_hours.sum() == 6
    assert days.planned_activity_hours.sum() == 32


def test_new_case_later_extends_housemate_quarantine_past_recovery():
    city = SyntheticCity(CityConfig(child_fraction=0, household_size_weights=(0, 0, 1)))
    cfg = scenario(population=3, initial_exposed=1, latent_hours=2, detection_delay_hours=0,
                   infectious_hours=3, household_quarantine_hours=4)
    rows = EpidemicModel(cfg, city=city).run().set_index("hour")
    # At t=0 case A notifies B,C until 4. At t=2 B notifies A,C until 6.
    assert rows.quarantine_orders.iloc[:8].tolist() == [0, 2, 2, 3, 3, 2, 2, 0]
    assert rows.isolation_orders.iloc[:8].tolist() == [0, 1, 1, 2, 1, 1, 0, 0]


def test_refusal_and_closures_use_one_counterfactual_schedule():
    cfg = scenario()
    refused = EpidemicModel(cfg, city=workers(), behavior=RefuseOrder()).run()
    assert refused.quarantine_orders.sum() > 0
    assert refused.lost_activity_hours.sum() == 0
    closed = EpidemicModel(cfg, city=workers(), behavior=RefuseOrder(), policy=CloseActivities()).run()
    assert closed.planned_activity_hours.sum() == closed.lost_activity_hours.sum() == 32
    assert closed.loc[:8, "lost_activity_hours"].sum() == 0


def test_school_closure_preserves_household_contacts():
    city = SyntheticCity(CityConfig(child_fraction=1, household_size_weights=(0, 1)))
    cfg = scenario(population=2, initial_infected=1, contacts_per_day=1_000_000,
                   transmission_probability=1, detection_delay_hours=0)
    rows = EpidemicModel(cfg, city=city, policy=CloseActivities()).run()
    assert rows.new_infections.sum() == 1
    assert rows.planned_activity_hours.sum() == rows.lost_activity_hours.sum() == 14


def test_activity_is_unknown_in_a_city_without_a_schedule():
    cfg = scenario(isolate_detected=False, household_quarantine_hours=0)
    history = EpidemicModel(cfg).run()
    assert history[["planned_activity_hours", "lost_activity_hours"]].isna().all().all()
    with pytest.raises(ValueError, match="require SyntheticCity"):
        EpidemicModel(scenario())
    with pytest.raises(ValueError, match="require SyntheticCity"):
        EpidemicModel(cfg, policy=CloseActivities()).step()


def test_households_demo_via_cli(tmp_path):
    cfg = Path(__file__).resolve().parents[1] / "configs" / "households_demo.json"
    assert main(["--config", str(cfg), "--output", str(tmp_path), "--no-plot"]) == 0
    history = pd.read_csv(next(tmp_path.glob("*/metrics.csv")))
    assert history.lost_activity_hours.sum() > 0
    assert (history.lost_activity_hours <= history.planned_activity_hours).all()
    assert (history[list("SEIR")].sum(axis=1) == 100).all()
    assert main(["--city", "synthetic", "--days", "1", "--output", str(tmp_path), "--no-plot"]) == 0


@pytest.mark.parametrize("changes", [{"city_type": "unknown"}, {"isolate_detected": 1},
                                     {"household_quarantine_hours": -1}])
def test_invalid_household_configuration(changes):
    with pytest.raises(ValueError):
        SimulationConfig(**changes)
