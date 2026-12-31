"""Current state is never stored. It is what replaying the events gives you."""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from types import MappingProxyType

from .events import CharacterAdded, DetailAdded, Event, SettingChanged


@dataclass(frozen=True)
class State:
    details: Mapping[str, DetailAdded] = field(default_factory=lambda: MappingProxyType({}))
    characters: Mapping[str, CharacterAdded] = field(default_factory=lambda: MappingProxyType({}))
    settings: Mapping[str, str] = field(default_factory=lambda: MappingProxyType({}))

    def visible_details(self) -> list[DetailAdded]:
        return [d for d in self.details.values() if d.visibility == "visible"]


def replay(events: Iterable[Event], start: State | None = None) -> State:
    start = start or State()
    details = dict(start.details)
    characters = dict(start.characters)
    settings = dict(start.settings)
    for event in events:
        match event:
            case DetailAdded():
                details[event.fact_id] = event
            case CharacterAdded():
                characters[event.character_id] = event
            case SettingChanged():
                settings[event.key] = event.value
    return State(
        MappingProxyType(details), MappingProxyType(characters), MappingProxyType(settings)
    )
