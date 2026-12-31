def identity_label(name: str | None, username: str | None) -> str:
    return " · ".join(part for part in (name, f"@{username}" if username else None) if part)
