"""Observer: services publish events, subscribers react."""

_subscribers: dict[str, list] = {}


def subscribe(event: str, handler) -> None:
    _subscribers.setdefault(event, []).append(handler)


def publish(event: str, **data) -> None:
    for handler in _subscribers.get(event, []):
        try:
            handler(**data)
        except Exception:
            pass  # a failing subscriber must never break the action
