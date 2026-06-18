from dataclasses import dataclass


@dataclass(frozen=True)
class OccurrenceCallback:
    occurrence_id: str
    action: str


@dataclass(frozen=True)
class PostponeCallback:
    occurrence_id: str
    minutes: int


def occurrence_callback(occurrence_id: str, action: str) -> str:
    value = f"occ:{occurrence_id}:{action}"
    if len(value.encode()) > 64:
        raise ValueError("Callback data is too long for Telegram")
    return value


def postpone_callback(occurrence_id: str, minutes: int) -> str:
    value = f"post:{occurrence_id}:{minutes}"
    if len(value.encode()) > 64:
        raise ValueError("Callback data is too long for Telegram")
    return value


def workspace_callback(workspace_id: str) -> str:
    value = f"ws:{workspace_id}:task"
    if len(value.encode()) > 64:
        raise ValueError("Callback data is too long for Telegram")
    return value


def assignee_callback(user_id: str) -> str:
    value = f"assignee:{user_id}"
    if len(value.encode()) > 64:
        raise ValueError("Callback data is too long for Telegram")
    return value


def parse_occurrence_callback(value: str) -> OccurrenceCallback:
    prefix, occurrence_id, action = value.split(":", maxsplit=2)
    if prefix != "occ" or not occurrence_id or not action:
        raise ValueError("Invalid occurrence callback")
    return OccurrenceCallback(occurrence_id=occurrence_id, action=action)


def parse_postpone_callback(value: str) -> PostponeCallback:
    prefix, occurrence_id, minutes = value.split(":", maxsplit=2)
    if prefix != "post" or not occurrence_id:
        raise ValueError("Invalid postpone callback")
    return PostponeCallback(occurrence_id=occurrence_id, minutes=int(minutes))
