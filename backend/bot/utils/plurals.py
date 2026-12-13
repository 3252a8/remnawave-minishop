def integer_plural_form(count: int, locale: str) -> str:
    """Return the one, few or many suffix used by localized integer units."""
    if locale.lower().replace("_", "-").split("-", 1)[0] in {"ru", "uk", "be"}:
        if count % 10 == 1 and count % 100 != 11:
            return "one"
        if count % 10 in (2, 3, 4) and count % 100 not in (12, 13, 14):
            return "few"
        return "many"
    return "one" if count == 1 else "many"
