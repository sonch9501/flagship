MASK = "********"


def mask(value, is_secret: bool):
    if not is_secret:
        return value
    return None if value in (None, "") else MASK
