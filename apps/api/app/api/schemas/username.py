from typing import Annotated

from pydantic import BeforeValidator, StringConstraints

from app.profiles.usernames import normalize_username


def normalize_input(value: object) -> object:
    return normalize_username(value) if isinstance(value, str) else value


Username = Annotated[str, StringConstraints(pattern=r"^[a-z0-9_]{3,24}$"), BeforeValidator(normalize_input)]
