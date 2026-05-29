import shutil
from dataclasses import dataclass

from rich.style import Style
from rich.text import Text

from engine.tile import Tile
from engine.world import World
from render.composite import CompositeCell


DARK_BG = (0, 0, 0)


@dataclass(frozen=True)
class Viewport:
    x: int
    y: int
    width: int
    height: int


def centered_viewport(world_width: int, world_height: int, view_width: int, view_height: int) -> Viewport:
    x = max(0, (world_width - view_width) // 2)
    y = max(0, (world_height - view_height) // 2)
    return Viewport(x=x, y=y, width=view_width, height=view_height)


def terminal_viewport(world: World, margin_x: int = 2, margin_y: int = 6) -> Viewport:
    term_size = shutil.get_terminal_size(fallback=(80, 24))
    view_width = min(world.width, max(20, term_size.columns - margin_x))
    view_height = min(world.height, max(10, term_size.lines - margin_y))
    return centered_viewport(world.width, world.height, view_width, view_height)


def _scale_rgb(color: tuple[int, int, int], factor: float) -> tuple[int, int, int]:
    return (
        int(color[0] * factor),
        int(color[1] * factor),
        int(color[2] * factor),
    )


def _blend_rgb(
    base: tuple[int, int, int],
    tint: tuple[int, int, int],
    amount: float,
) -> tuple[int, int, int]:
    amount = max(0.0, min(1.0, amount))
    return (
        int(base[0] + (tint[0] - base[0]) * amount),
        int(base[1] + (tint[1] - base[1]) * amount),
        int(base[2] + (tint[2] - base[2]) * amount),
    )


def _apply_light_tint(
    color: tuple[int, int, int],
    brightness: float,
    light_tint: tuple[int, int, int],
) -> tuple[int, int, int]:
    if light_tint == (255, 255, 255) or brightness <= 0.0:
        return color
    return _blend_rgb(color, light_tint, min(1.0, brightness * 0.35))


def composite_tile(
    tile: Tile,
    brightness: float,
    light_tint: tuple[int, int, int] = (255, 255, 255),
) -> CompositeCell:
    layers = tile.objects_for_render()
    top = layers[-1]
    ground = tile.ground
    fg = _scale_rgb(top.fg, 0.35 + 0.65 * brightness)
    bg = _scale_rgb(ground.fg, 0.15 + 0.85 * brightness)
    fg = _apply_light_tint(fg, brightness, light_tint)
    bg = _apply_light_tint(bg, brightness * 0.75, light_tint)
    return CompositeCell(char=top.char, fg=fg, bg=bg)


def composite_dark() -> CompositeCell:
    return CompositeCell(" ", DARK_BG, DARK_BG)


class TerminalRenderer:
    def __init__(self) -> None:
        self._cells: list[list[CompositeCell]] | None = None
        self._viewport: Viewport | None = None

    def _composite_at(self, world: World, world_x: int, world_y: int) -> CompositeCell:
        if not world.in_bounds(world_x, world_y):
            return composite_dark()
        if not world.lighting.is_visible(world_x, world_y):
            return composite_dark()
        brightness = world.lighting.brightness[world_y][world_x]
        light_tint = world.lighting.tint[world_y][world_x]
        return composite_tile(world.tile(world_x, world_y), brightness, light_tint)

    def snapshot(self, world: World, viewport: Viewport) -> list[list[CompositeCell]]:
        rows: list[list[CompositeCell]] = []

        for screen_y in range(viewport.height):
            world_y = viewport.y + screen_y
            row: list[CompositeCell] = []
            for screen_x in range(viewport.width):
                world_x = viewport.x + screen_x
                row.append(self._composite_at(world, world_x, world_y))
            rows.append(row)

        return rows

    def _update_dirty_cells(
        self,
        world: World,
        viewport: Viewport,
        dirty: set[tuple[int, int]],
    ) -> None:
        assert self._cells is not None
        for world_x, world_y in dirty:
            screen_x = world_x - viewport.x
            screen_y = world_y - viewport.y
            if 0 <= screen_x < viewport.width and 0 <= screen_y < viewport.height:
                self._cells[screen_y][screen_x] = self._composite_at(world, world_x, world_y)

    def render_frame(self, world: World, viewport: Viewport) -> Text:
        dirty = world.take_dirty_tiles()
        if self._cells is None or self._viewport != viewport:
            self._cells = self.snapshot(world, viewport)
            self._viewport = viewport
        elif dirty:
            self._update_dirty_cells(world, viewport, dirty)

        frame = Text(_status_line(world, viewport) + "\n")

        assert self._cells is not None
        for row_idx, row in enumerate(self._cells):
            for cell in row:
                frame.append(cell.char, style=_cell_style(cell))
            if row_idx < len(self._cells) - 1:
                frame.append("\n")

        return frame


def _cell_style(cell: CompositeCell) -> Style:
    fr, fg, fb = cell.fg
    br, bg, bb = cell.bg
    return Style(color=f"rgb({fr},{fg},{fb})", bgcolor=f"rgb({br},{bg},{bb})")


def _status_line(world: World, viewport: Viewport) -> str:
    adventurer = world.adventurer()
    center = world.width // 2 - 1
    center_temp = world.temperature.at(center, center)
    neighbor_temp = world.temperature.at(center + 1, center)
    state = "PAUSED" if world.paused else "RUNNING"
    if adventurer is None:
        adventurer_info = "no adventurer"
    else:
        adventurer_info = (
            f"adventurer {adventurer.temperature:.0f}C i={adventurer.intensity:.2f}"
        )
    return (
        f"{state} | world {world.width}x{world.height} | "
        f"view ({viewport.x},{viewport.y}) {viewport.width}x{viewport.height} | "
        f"{adventurer_info} | tile {center_temp:.0f}C adj {neighbor_temp:.0f}C | "
        f"ZQSD move adventurer | space pause x quit"
    )
