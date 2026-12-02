from dataclasses import replace

import pandas as pd
import pytest

from src.config import SimulationConfig
from src.model import EpidemicModel
from src.contracts import BehaviorDecision


def test_observation_at_onset_overflow_and_release():
    cfg = SimulationConfig(population=3, initial_infected=2, initial_exposed=1, days=1,
                           latent_hours=1, infectious_hours=3, detection_probability=1,
                           care_probability=1, detection_delay_hours=0, care_delay_hours=0,
                           bed_capacity=1)
    rows = EpidemicModel(cfg).run().set_index("hour")
    assert rows.detected_infectious[:5].tolist() == [2, 3, 3, 1, 0]
    assert (rows.detected_infectious == rows.I).all()
    assert (rows.public_risk == rows.I / 3).all()
    assert (rows.care_demand == rows.I).all()
    assert (rows.occupied_beds == rows.I.clip(upper=1)).all()
    assert (rows.unmet_care == rows.I - rows.occupied_beds).all()


def test_behavior_receives_only_detected_risk():
    seen = []
    class Observer:
        def decide(self, agent, rules, public_risk, rng):
            seen.append((agent.detected, public_risk))
            return BehaviorDecision()

    cfg = SimulationConfig(population=1, initial_infected=1, days=1, infectious_hours=4,
                           detection_delay_hours=2, detection_probability=1,
                           care_delay_hours=4, care_probability=1)
    history = EpidemicModel(cfg, behavior=Observer()).run()
    assert seen[:5] == [(False, 0), (False, 0), (True, 1), (True, 1), (False, 0)]
    assert not history.care_demand.any()


def test_observation_alone_does_not_change_base_trajectory():
    cfg = SimulationConfig(population=60, initial_infected=5, days=8, care_delay_hours=1,
                           detection_delay_hours=1)
    a = EpidemicModel(replace(cfg, detection_probability=0, care_probability=0)).run()
    b = EpidemicModel(replace(cfg, detection_probability=1, care_probability=1)).run()
    assert a.detected_infectious.sum() == a.care_demand.sum() == 0
    assert b.detected_infectious.sum() > 0
    pd.testing.assert_frame_equal(a[list("SEIR")], b[list("SEIR")])


@pytest.mark.parametrize("changes", [
    {"detection_probability": 1.1}, {"care_probability": float("nan")},
    {"detection_delay_hours": -1}, {"care_delay_hours": 1.5}, {"bed_capacity": 0},
])
def test_health_config_validation(changes):
    with pytest.raises(ValueError):
        SimulationConfig(**changes)
