import math
from dataclasses import dataclass, field
from typing import Iterator

from engine.objects import LightEmitter

VISIBILITY_THRESHOLD = 0.08
AMBIENT_LIGHT = 0.1
LIGHT_SOURCE_SCALE = 0.4
BEAM_MIN_DOT = 0.55


NEUTRAL_LIGHT_TINT = (255, 255, 255)


@dataclass
class LightingState:
    brightness: list[list[float]] = field(default_factory=list)
    tint: list[list[tuple[int, int, int]]] = field(default_factory=list)

    def update(
        self,
        light_sources: list[tuple[LightEmitter, int, int]],
        blocker_grid: list[list[bool]],
        width: int,
        height: int,
    ) -> None:
        self.brightness = [[AMBIENT_LIGHT for _ in range(width)] for _ in range(height)]
        self.tint = [[NEUTRAL_LIGHT_TINT for _ in range(width)] for _ in range(height)]

        for source, sx, sy in light_sources:
            source.sync_appearance()
            radius = source.light_radius()
            radius_sq = radius * radius
            source_x = sx + 0.5
            source_y = sy + 0.5
            intensity = source.effective_light_intensity()
            source_tint = source.light_color()

            y_min = max(0, sy - int(math.ceil(radius)))
            y_max = min(height, sy + int(math.ceil(radius)) + 1)
            x_min = max(0, sx - int(math.ceil(radius)))
            x_max = min(width, sx + int(math.ceil(radius)) + 1)

            for y in range(y_min, y_max):
                cell_center_y = y + 0.5
                dy = cell_center_y - source_y
                for x in range(x_min, x_max):
                    dx = x + 0.5 - source_x
                    dist_sq = dx * dx + dy * dy
                    if dist_sq > radius_sq:
                        continue
                    if is_in_shadow(sx, sy, x, y, blocker_grid):
                        continue

                    distance = math.sqrt(dist_sq)
                    level = _brightness_at_distance(intensity * LIGHT_SOURCE_SCALE, distance)
                    if source.is_directional():
                        level *= _beam_factor(dx, dy, source.light_facing())
                    if level > self.brightness[y][x]:
                        self.brightness[y][x] = level
                        self.tint[y][x] = source_tint

            source_brightness = _brightness_at_distance(intensity * LIGHT_SOURCE_SCALE, 0.0)
            if source_brightness > self.brightness[sy][sx]:
                self.brightness[sy][sx] = source_brightness
                self.tint[sy][sx] = source_tint

    def is_visible(self, x: int, y: int) -> bool:
        return self.brightness[y][x] >= VISIBILITY_THRESHOLD


def _beam_factor(
    dx: float,
    dy: float,
    facing: tuple[int, int],
    min_dot: float = BEAM_MIN_DOT,
) -> float:
    fx, fy = facing
    length = math.hypot(fx, fy)
    if length < 1e-9:
        return 1.0
    fx /= length
    fy /= length
    dist = math.hypot(dx, dy)
    if dist < 1e-9:
        return 1.0
    dot = (dx * fx + dy * fy) / dist
    if dot < min_dot:
        return 0.0
    return (dot - min_dot) / (1.0 - min_dot) * (1.0 + dot * 0.4)


def _brightness_at_distance(intensity: float, distance: float) -> float:
    if intensity <= 0:
        return 0.0
    falloff = (1.0 + distance * 0.2) ** 2
    return min(1.0, intensity / falloff)


def is_in_shadow(
    source_x: int,
    source_y: int,
    target_x: int,
    target_y: int,
    blockers: list[list[bool]],
) -> bool:
    if source_x == target_x and source_y == target_y:
        return False

    first = True
    for cx, cy in _bresenham_line(source_x, source_y, target_x, target_y):
        if first:
            first = False
            continue
        if cx == target_x and cy == target_y:
            break
        if blockers[cy][cx]:
            return True
    return False


def _bresenham_line(x0: int, y0: int, x1: int, y1: int) -> Iterator[tuple[int, int]]:
    dx = abs(x1 - x0)
    dy = abs(y1 - y0)
    sx = 1 if x0 < x1 else -1
    sy = 1 if y0 < y1 else -1
    err = dx - dy
    x, y = x0, y0
    while True:
        yield x, y
        if x == x1 and y == y1:
            break
        e2 = 2 * err
        if e2 > -dy:
            err -= dy
            x += sx
        if e2 < dx:
            err += dx
            y += sy
