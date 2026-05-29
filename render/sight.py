from engine.lighting import is_in_shadow

def adventurer_can_see(
    x: int,
    y: int,
    origin: tuple[int, int] | None,
    blockers: list[list[bool]],
) -> bool:
    """True when the tile is in the adventurer's line of sight."""
    if origin is None:
        return True
    ax, ay = origin
    return not is_in_shadow(ax, ay, x, y, blockers)
