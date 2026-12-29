"""Wording shared by explanations, reports and answers."""


def counted(number: int, noun: str) -> str:
    """"1 skill", "2 skills"."""
    return f"{number} {noun}" + ("" if number == 1 else "s")
