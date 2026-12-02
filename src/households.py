"""Case-triggered stay-home orders and hourly attendance in the synthetic city."""

from collections import defaultdict
from collections.abc import Iterable, Mapping
from random import Random

from src.agent import PersonAgent
from src.city import SyntheticCity
from src.contracts import AgentView, BehaviorDecision, PolicyRules


class HouseholdResponse:
    def __init__(self, city: SyntheticCity):
        self.city = city
        self.members = defaultdict(list)
        self.quarantine_until: dict[int, int] = {}

    def initialize(self, people: Iterable[PersonAgent], rng: Random) -> None:
        # Household assignments are needed before behavior decisions at hour zero.
        ids = [person.unique_id for person in people]
        self.city.generate(ids, rng)
        for key in ids:
            self.members[self.city.resident(key).home].append(key)

    def notify_households(self, people: Iterable[PersonAgent], hour: int, duration: int) -> None:
        for person in people:
            if person.detected_since == hour:
                home = self.city.resident(person.unique_id).home
                for member in self.members[home]:
                    if member != person.unique_id:
                        self.quarantine_until[member] = hour + duration

    def apply(self, views: tuple[AgentView, ...], planned: Mapping[int, str],
              decisions: Mapping[int, BehaviorDecision], rules: PolicyRules) -> tuple[dict[int, str], int, int]:
        locations = dict(planned)
        planned_hours = lost_hours = 0
        for person in views:
            key = person.unique_id
            resident = self.city.resident(key)
            place = planned[key]
            at_work = place == resident.workplace
            at_school = place == resident.school
            activity = at_work or at_school
            planned_hours += int(activity)
            closed = (at_work and rules.close_workplaces) or (at_school and rules.close_schools)
            ordered = person.isolation_ordered or person.quarantine_ordered
            if closed or (ordered and decisions[key].follows_stay_home):
                locations[key] = resident.home
                lost_hours += int(activity)
        return locations, planned_hours, lost_hours
