from dataclasses import dataclass


@dataclass(frozen=True)
class CompositeCell:
    char: str
    fg: tuple[int, int, int]
    bg: tuple[int, int, int]
    italic: bool = False
