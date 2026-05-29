import numpy as np

AMBIENT_CELSIUS = 15.0
DIFFUSION_RATE = 10.0
COOLING_RATE = 0.8


class TemperatureField:
    def __init__(self, width: int, height: int, ambient: float = AMBIENT_CELSIUS) -> None:
        self.width = width
        self.height = height
        self.ambient = ambient
        self._grid = np.full((height, width), ambient, dtype=np.float64)
        self._buffer = np.empty_like(self._grid)

    def at(self, x: int, y: int) -> float:
        return float(self._grid[y, x])

    def step(
        self,
        dt: float,
        heat_sources: list[tuple[float, float, int, int]],
    ) -> None:
        """Spread heat to cardinal neighbors, cool toward ambient, apply sources."""
        grid = self._grid
        new_grid = self._buffer

        neighbor_sum = np.zeros_like(grid)
        neighbor_count = np.zeros_like(grid)

        neighbor_sum[1:, :] += grid[:-1, :]
        neighbor_count[1:, :] += 1
        neighbor_sum[:-1, :] += grid[1:, :]
        neighbor_count[:-1, :] += 1
        neighbor_sum[:, 1:] += grid[:, :-1]
        neighbor_count[:, 1:] += 1
        neighbor_sum[:, :-1] += grid[:, 1:]
        neighbor_count[:, :-1] += 1

        neighbor_avg = neighbor_sum / neighbor_count
        diffusion = DIFFUSION_RATE * dt * (neighbor_avg - grid)
        cooling = COOLING_RATE * dt * (self.ambient - grid)
        np.copyto(new_grid, grid + diffusion + cooling)

        for target_temp, strength, x, y in heat_sources:
            if strength <= 0:
                continue
            maintained = self.ambient + (target_temp - self.ambient) * strength
            new_grid[y, x] = maintained

        self._grid, self._buffer = new_grid, grid
