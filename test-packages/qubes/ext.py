class Extension:
    pass


def handler(*_events, **_kwargs):
    def decorator(func):
        return func

    return decorator
