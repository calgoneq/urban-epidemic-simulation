"""Mesa agent and the health-state transitions owned by the core engine."""

from mesa import Agent

from src.contracts import AgentView, HealthState


class PersonAgent(Agent):
    def __init__(self, model, state: HealthState = HealthState.SUSCEPTIBLE):
        super().__init__(model)
        self.state = state
        self.state_since_hour = 0
        self.location_id = "community"
        self.detected_since: int | None = None
        self.needs_care = False
        self._observe(0)

    def _observe(self, hour: int) -> None:
        if self.state is not HealthState.INFECTIOUS:
            return
        elapsed = hour - self.state_since_hour
        config = self.model.config
        if elapsed == config.detection_delay_hours:
            if self.model.health_rng.random() < config.detection_probability:
                self.detected_since = hour
        if elapsed == config.care_delay_hours:
            self.needs_care = self.model.health_rng.random() < config.care_probability

    def view(self, *, isolation_ordered: bool = False, quarantine_ordered: bool = False) -> AgentView:
        return AgentView(self.unique_id, self.state, self.location_id,
                         self.detected_since is not None, isolation_ordered, quarantine_ordered)

    def expose(self, hour: int) -> None:
        if self.state is not HealthState.SUSCEPTIBLE:
            raise ValueError("Only a susceptible agent can become exposed.")
        self.state = HealthState.EXPOSED
        self.state_since_hour = hour

    def advance_health(self, hour: int) -> None:
        elapsed = hour - self.state_since_hour
        if self.state is HealthState.EXPOSED and elapsed >= self.model.config.latent_hours:
            self.state = HealthState.INFECTIOUS
            self.state_since_hour = hour
        elif (
            self.state is HealthState.INFECTIOUS
            and elapsed >= self.model.config.infectious_hours
        ):
            self.state = HealthState.RECOVERED
            self.state_since_hour = hour
            self.detected_since = None
            self.needs_care = False
        self._observe(hour)
