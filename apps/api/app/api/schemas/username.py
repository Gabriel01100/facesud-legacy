from typing import Annotated

from pydantic import BeforeValidator, StringConstraints


def normalize_username(value: object) -> object:
    return value.strip().removeprefix("@").lower() if isinstance(value, str) else value


Username = Annotated[str, StringConstraints(pattern=r"^[a-z0-9_]{3,24}$"), BeforeValidator(normalize_username)]
