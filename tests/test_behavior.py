import random
from random import Random

import pandas as pd
import pytest

from src.behavior import AdaptiveBehavior, BehaviorConfig, NeutralBehavior
from src.config import SimulationConfig
from src.contracts import AgentView, HealthState, PolicyRules
from src.model import EpidemicModel
from src.policies import ConstantRestrictions


def _agent(unique_id: int = 1) -> AgentView:
    return AgentView(unique_id=unique_id, state=HealthState.SUSCEPTIBLE, location_id="community")


def test_reproducibility_with_same_seed_and_no_global_rng_use():
    rules = PolicyRules(name="moderate", contact_multiplier=0.5)
    b1 = AdaptiveBehavior()
    b2 = AdaptiveBehavior()

    # Global RNG state must not affect or be affected by AdaptiveBehavior.
    random.seed(111)
    expected_global = random.random()

    random.seed(111)
    rng1 = Random(42)
    decisions1 = [
        b1.decide(_agent(uid), rules, public_risk=0.1, rng=rng1)
        for _ in range(10)
        for uid in (1, 2, 3)
    ]

    random.seed(999)
    rng2 = Random(42)
    decisions2 = [
        b2.decide(_agent(uid), rules, public_risk=0.1, rng=rng2)
        for _ in range(10)
        for uid in (1, 2, 3)
    ]

    assert decisions1 == decisions2
    for uid in (1, 2, 3):
        assert b1.traits_for(uid) == b2.traits_for(uid)
        assert b1.fatigue_for(uid) == b2.fatigue_for(uid)

    random.seed(111)
    assert random.random() == expected_global


def test_model_run_is_reproducible_for_same_seed():
    config = SimulationConfig(population=40, initial_infected=3, days=5, seed=77)
    h1 = EpidemicModel(config, behavior=AdaptiveBehavior(), policy=ConstantRestrictions(0.5)).run()
    h2 = EpidemicModel(config, behavior=AdaptiveBehavior(), policy=ConstantRestrictions(0.5)).run()
    pd.testing.assert_frame_equal(h1, h2)


@pytest.mark.parametrize("public_risk", [0.0, 0.5, 1.0, 2.0])
@pytest.mark.parametrize("policy_mult", [0.0, 0.5, 1.0])
def test_multipliers_always_within_unit_interval(public_risk, policy_mult):
    config = BehaviorConfig(
        compliance_range=(0.0, 1.0),
        risk_sensitivity_range=(0.0, 1.0),
        fatigue_buildup_per_day=24.0,  # reaches max fatigue in 1 hour at full lockdown
        policy_weight=5.0,
        risk_weight=5.0,
        transmission_caution_scale=2.0,
    )
    behavior = AdaptiveBehavior(config)
    rules = PolicyRules(name="test", contact_multiplier=policy_mult)
    rng = Random(7)
    for hour in range(25):
        decision = behavior.decide(_agent(1), rules, public_risk=public_risk, rng=rng)
        assert 0.0 <= decision.contact_multiplier <= 1.0
        assert 0.0 <= decision.transmission_multiplier <= 1.0


def test_disable_fatigue_control_case():
    rules = PolicyRules(name="lockdown", contact_multiplier=0.2)
    with_fatigue = AdaptiveBehavior(BehaviorConfig(enable_fatigue=True))
    without_fatigue = AdaptiveBehavior(BehaviorConfig(enable_fatigue=False))

    rng1 = Random(123)
    rng2 = Random(123)
    agent = _agent(1)

    decisions_with = [with_fatigue.decide(agent, rules, public_risk=0.0, rng=rng1) for _ in range(48)]
    decisions_without = [without_fatigue.decide(agent, rules, public_risk=0.0, rng=rng2) for _ in range(48)]

    # Without fatigue, discipline never erodes under constant restrictions.
    assert without_fatigue.fatigue_for(1) == 0.0
    assert all(d == decisions_without[0] for d in decisions_without)

    # With fatigue, fatigue builds up and contact_multiplier increases over time.
    assert with_fatigue.fatigue_for(1) > 0.0
    assert decisions_with[0] == decisions_without[0]
    assert decisions_with[-1].contact_multiplier > decisions_with[0].contact_multiplier


def test_fatigue_recovers_when_restrictions_lifted():
    behavior = AdaptiveBehavior(BehaviorConfig(fatigue_buildup_per_day=1.2, fatigue_recovery_per_day=0.6))
    rng = Random(5)
    agent = _agent(1)

    lockdown = PolicyRules(name="lockdown", contact_multiplier=0.0)
    open_rules = PolicyRules(name="open", contact_multiplier=1.0)

    for _ in range(10):
        behavior.decide(agent, lockdown, public_risk=0.0, rng=rng)
    peak_fatigue = behavior.fatigue_for(1)
    assert peak_fatigue > 0.0

    for _ in range(10):
        behavior.decide(agent, open_rules, public_risk=0.0, rng=rng)
    assert behavior.fatigue_for(1) < peak_fatigue


def test_heterogeneity_and_public_risk_response():
    behavior = AdaptiveBehavior(BehaviorConfig(enable_fatigue=False))
    rules = PolicyRules(name="mild", contact_multiplier=0.7)
    rng = Random(99)

    # Different agents respond differently to the same rules.
    decisions_low_risk = [
        behavior.decide(_agent(uid), rules, public_risk=0.0, rng=rng)
        for uid in range(1, 11)
    ]
    assert len({d.contact_multiplier for d in decisions_low_risk}) > 1

    # Higher public_risk reduces risky behavior (lowers multipliers).
    decisions_high_risk = [
        behavior.decide(_agent(uid), rules, public_risk=0.6, rng=rng)
        for uid in range(1, 11)
    ]
    for low, high in zip(decisions_low_risk, decisions_high_risk):
        assert high.contact_multiplier < low.contact_multiplier
        assert high.transmission_multiplier < low.transmission_multiplier


def test_adaptive_behavior_affects_epidemic_model():
    config = SimulationConfig(population=80, initial_infected=5, days=15, seed=11)
    neutral = EpidemicModel(config, behavior=NeutralBehavior()).run()
    adaptive = EpidemicModel(config, behavior=AdaptiveBehavior()).run()

    assert (adaptive["mean_behavior_contact_multiplier"] <= 1.0).all()
    assert (adaptive["mean_behavior_contact_multiplier"] >= 0.0).all()
    assert adaptive["mean_behavior_contact_multiplier"].iloc[-1] < 1.0
    assert adaptive["cumulative_infections"].iloc[-1] < neutral["cumulative_infections"].iloc[-1]


@pytest.mark.parametrize("kwargs", [
    {"compliance_range": (0.8, 0.2)},
    {"compliance_range": (-0.1, 0.5)},
    {"risk_sensitivity_range": (0.0, 1.2)},
    {"fatigue_buildup_per_day": -0.1},
    {"fatigue_recovery_per_day": float("nan")},
    {"fatigue_penalty": 1.1},
    {"policy_weight": -1.0},
    {"risk_weight": True},
    {"enable_fatigue": 1},
])
def test_behavior_config_rejects_invalid_values(kwargs):
    with pytest.raises(ValueError):
        BehaviorConfig(**kwargs)
