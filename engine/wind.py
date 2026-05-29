import numpy as np

NOISE_SCALE = 0.12
DRIFT_SPEED = 0.18


def _fade(t: np.ndarray) -> np.ndarray:
    return t * t * t * (t * (t * 6.0 - 15.0) + 10.0)


def _lerp(a: np.ndarray, b: np.ndarray, t: np.ndarray) -> np.ndarray:
    return a + t * (b - a)


def _grad(hash_val: np.ndarray, x: np.ndarray, y: np.ndarray) -> np.ndarray:
    h = hash_val & 3
    u = np.where(h < 2, x, y)
    v = np.where(h < 2, y, x)
    return np.where(h & 1, -u, u) + np.where(h & 2, -v, v)


class WindField:
    def __init__(self, width: int, height: int, seed: int = 42) -> None:
        self.width = width
        self.height = height
        self._time = 0.0
        rng = np.random.default_rng(seed)
        self._perm = np.arange(256, dtype=np.int32)
        rng.shuffle(self._perm)
        self._perm = np.concatenate([self._perm, self._perm])
        self._grid = np.zeros((height, width), dtype=np.float64)
        self._rebuild_grid()

    def at(self, x: int, y: int) -> float:
        return float(self._grid[y, x])

    def step(self, dt: float) -> None:
        self._time += dt * DRIFT_SPEED
        self._rebuild_grid()

    def _rebuild_grid(self) -> None:
        width = self.width
        height = self.height
        perm = self._perm
        time_offset = self._time

        xs = np.arange(width, dtype=np.float64)
        ys = np.arange(height, dtype=np.float64)
        x_coords, y_coords = np.meshgrid(xs, ys)

        sample_x = x_coords * NOISE_SCALE + time_offset
        sample_y = y_coords * NOISE_SCALE + time_offset * 0.7

        x0 = np.floor(sample_x).astype(np.int32)
        y0 = np.floor(sample_y).astype(np.int32)
        x1 = x0 + 1
        y1 = y0 + 1

        sx = sample_x - x0
        sy = sample_y - y0
        u = _fade(sx)
        v = _fade(sy)

        aa = perm[perm[x0 & 255] + (y0 & 255)]
        ab = perm[perm[x0 & 255] + (y1 & 255)]
        ba = perm[perm[x1 & 255] + (y0 & 255)]
        bb = perm[perm[x1 & 255] + (y1 & 255)]

        x0f = sx
        y0f = sy
        x1f = sx - 1.0
        y1f = sy - 1.0

        n00 = _grad(aa, x0f, y0f)
        n01 = _grad(ab, x0f, y1f)
        n10 = _grad(ba, x1f, y0f)
        n11 = _grad(bb, x1f, y1f)

        nx0 = _lerp(n00, n10, u)
        nx1 = _lerp(n01, n11, u)
        noise = _lerp(nx0, nx1, v)

        self._grid = (noise + 1.0) * 0.5
