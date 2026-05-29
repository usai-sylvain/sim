AMBIENT_MOISTURE = 0.65
DRY_RATE = 3.0
NEIGHBOR_DRY_RATE = 1.0

class MoistureField:
    def __init__(self, width: int, height: int, ambient: float = AMBIENT_MOISTURE) -> None:
        self.width = width
        self.height = height
        self.ambient = ambient
        self.grid: list[list[float]] = [[ambient for _ in range(width)] for _ in range(height)]

    def at(self, x: int, y: int) -> float:
        return self.grid[y][x]

    def set(self, x: int, y: int, value: float) -> None:
        self.grid[y][x] = max(0.0, min(1.0, value))

    def dry_tile(self, x: int, y: int) -> None:
        self.grid[y][x] = 0.0

    def moisten_tile(self, x: int, y: int, amount: float) -> None:
        self.set(x, y, self.grid[y][x] + amount)

    def dry_by_amount(self, x: int, y: int, amount: float) -> None:
        self.set(x, y, self.grid[y][x] - amount)

    def step(self, dt: float, fire_tiles: list[tuple[int, int]]) -> None:
        for x, y in fire_tiles:
            self.dry_tile(x, y)
            for nx, ny in _cardinal_neighbors(x, y):
                if not _in_bounds(nx, ny, self.width, self.height):
                    continue
                current = self.grid[ny][nx]
                self.grid[ny][nx] = max(0.0, current - NEIGHBOR_DRY_RATE * dt)


def _cardinal_neighbors(x: int, y: int) -> list[tuple[int, int]]:
    return [(x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)]


def _in_bounds(x: int, y: int, width: int, height: int) -> bool:
    return 0 <= x < width and 0 <= y < height
