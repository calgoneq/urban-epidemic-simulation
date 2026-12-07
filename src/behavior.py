"""Behavioral models: baseline neutral behavior and adaptive fatigue/risk behavior (R-01).

``AdaptiveBehavior`` implements the ``BehaviorModel`` protocol from ``src/contracts.py``.
For each agent (keyed by ``agent.unique_id``), it draws fixed individual traits once
using only the ``rng`` passed by the model:

- ``compliance`` in ``[0, 1]`` (dimensionless): baseline willingness to follow restrictions.
- ``risk_sensitivity`` in ``[0, 1]`` (dimensionless): sensitivity to ``public_risk``.

It also tracks per-agent ``fatigue`` in ``[0, 1]`` (dimensionless, initially ``0.0``):
when ``enable_fatigue=True``, fatigue grows each hour under active restrictions
(``1 - rules.contact_multiplier > 0``) and recovers when restrictions are lifted.
When ``enable_fatigue=False``, fatigue stays ``0.0`` (control case).

Hourly decision formula:
    effective_compliance = clip(compliance * (1 - fatigue_penalty * fatigue), 0, 1)
    caution = (
        policy_weight * effective_compliance * (1 - rules.contact_multiplier)
        + risk_weight * risk_sensitivity * clip(public_risk, 0, 1)
    )
    contact_multiplier = clip(1 - caution, 0, 1)
    transmission_multiplier = clip(1 - transmission_caution_scale * caution, 0, 1)

Create a new ``AdaptiveBehavior`` instance for each independent simulation run.
"""

from dataclasses import dataclass
import math
from random import Random

from src.contracts import AgentView, BehaviorDecision, PolicyRules


def _clip_unit(value: float) -> float:
    return min(1.0, max(0.0, float(value)))


def _validate_unit_number(name: str, value: float) -> None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a number in [0, 1].")
    if not math.isfinite(value) or not 0.0 <= value <= 1.0:
        raise ValueError(f"{name} must be a number in [0, 1].")


def _validate_non_negative_number(name: str, value: float) -> None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a finite non-negative number.")
    if not math.isfinite(value) or value < 0.0:
        raise ValueError(f"{name} must be a finite non-negative number.")


def _validate_unit_range(name: str, bounds: tuple[float, float]) -> None:
    if not isinstance(bounds, tuple) or len(bounds) != 2:
        raise ValueError(f"{name} must be a (min, max) tuple.")
    low, high = bounds
    _validate_unit_number(f"{name}[0]", low)
    _validate_unit_number(f"{name}[1]", high)
    if low > high:
        raise ValueError(f"{name} minimum cannot exceed maximum.")


class NeutralBehavior:
    def decide(
        self, agent: AgentView, rules: PolicyRules, public_risk: float, rng: Random
    ) -> BehaviorDecision:
        return BehaviorDecision()


@dataclass(frozen=True)
class AgentTraits:
    """Fixed per-agent behavioral parameters drawn from the model RNG."""

    compliance: float
    risk_sensitivity: float


@dataclass(frozen=True)
class BehaviorConfig:
    """Parameters for ``AdaptiveBehavior`` (demonstration defaults)."""

    compliance_range: tuple[float, float] = (0.2, 1.0)
    risk_sensitivity_range: tuple[float, float] = (0.1, 1.0)
    fatigue_buildup_per_day: float = 0.08  # 1/day at full lockdown
    fatigue_recovery_per_day: float = 0.04  # 1/day with no restrictions
    fatigue_penalty: float = 0.7  # max relative reduction of compliance at fatigue=1
    policy_weight: float = 0.5
    risk_weight: float = 0.8
    transmission_caution_scale: float = 0.5
    enable_fatigue: bool = True

    def __post_init__(self) -> None:
        _validate_unit_range("compliance_range", self.compliance_range)
        _validate_unit_range("risk_sensitivity_range", self.risk_sensitivity_range)
        _validate_non_negative_number("fatigue_buildup_per_day", self.fatigue_buildup_per_day)
        _validate_non_negative_number("fatigue_recovery_per_day", self.fatigue_recovery_per_day)
        _validate_unit_number("fatigue_penalty", self.fatigue_penalty)
        _validate_non_negative_number("policy_weight", self.policy_weight)
        _validate_non_negative_number("risk_weight", self.risk_weight)
        _validate_non_negative_number(
            "transmission_caution_scale", self.transmission_caution_scale
        )
        if type(self.enable_fatigue) is not bool:
            raise ValueError("enable_fatigue must be a boolean.")


class AdaptiveBehavior:
    """Heterogeneous agent behavior with restriction fatigue and risk response."""

    def __init__(self, config: BehaviorConfig | None = None) -> None:
        self.config = config if config is not None else BehaviorConfig()
        self._traits: dict[int, AgentTraits] = {}
        self._fatigue: dict[int, float] = {}

    def traits_for(self, agent_id: int) -> AgentTraits | None:
        return self._traits.get(agent_id)

    def fatigue_for(self, agent_id: int) -> float:
        return self._fatigue.get(agent_id, 0.0)

    def _get_or_create_traits(self, agent_id: int, rng: Random) -> AgentTraits:
        traits = self._traits.get(agent_id)
        if traits is None:
            traits = AgentTraits(
                compliance=rng.uniform(*self.config.compliance_range),
                risk_sensitivity=rng.uniform(*self.config.risk_sensitivity_range),
            )
            self._traits[agent_id] = traits
            self._fatigue[agent_id] = 0.0
        return traits

    def _update_fatigue(self, agent_id: int, restriction_strength: float) -> None:
        if not self.config.enable_fatigue:
            self._fatigue[agent_id] = 0.0
            return
        current = self._fatigue[agent_id]
        if restriction_strength > 0.0:
            delta = (self.config.fatigue_buildup_per_day / 24.0) * restriction_strength
        else:
            delta = -(self.config.fatigue_recovery_per_day / 24.0)
        self._fatigue[agent_id] = _clip_unit(current + delta)

    def decide(
        self, agent: AgentView, rules: PolicyRules, public_risk: float, rng: Random
    ) -> BehaviorDecision:
        if isinstance(public_risk, bool) or not isinstance(public_risk, (int, float)):
            raise ValueError("public_risk must be a finite number.")
        if not math.isfinite(public_risk):
            raise ValueError("public_risk must be a finite number.")

        traits = self._get_or_create_traits(agent.unique_id, rng)
        fatigue = self._fatigue[agent.unique_id] if self.config.enable_fatigue else 0.0

        restriction_strength = 1.0 - rules.contact_multiplier
        effective_compliance = _clip_unit(
            traits.compliance * (1.0 - self.config.fatigue_penalty * fatigue)
        )
        caution = (
            self.config.policy_weight * effective_compliance * restriction_strength
            + self.config.risk_weight * traits.risk_sensitivity * _clip_unit(public_risk)
        )
        decision = BehaviorDecision(
            contact_multiplier=_clip_unit(1.0 - caution),
            transmission_multiplier=_clip_unit(
                1.0 - self.config.transmission_caution_scale * caution
            ),
        )
        self._update_fatigue(agent.unique_id, restriction_strength)
        return decision
