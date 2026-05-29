import random

from engine.lighting import VISIBILITY_THRESHOLD, LightingState
from engine.objects import (
    Boulder,
    Demon,
    Driad,
    Fire,
    GameObject,
    Glow,
    GridBoulder,
    Grass,
    HeatEmitter,
    LightEmitter,
)
from engine.moisture import MoistureField
from engine.temperature import TemperatureField
from engine.tile import Tile

WORLD_SIZE = 60
TURN_DT = 0.2
CREATURE_MOVE_DELAYS = (0.12, 0.35)
CARDINAL_DIRECTIONS = ((0, -1), (0, 1), (-1, 0), (1, 0))
MOISTURE_IGNITE_THRESHOLD = 0.3
COMBUSTION_MIN_ROUNDS = 6
COMBUSTION_ROUNDS_PER_FUEL = 10
COMBUSTION_SPREAD_CHANCE = 0.75
GRASS_SPREAD_RATE = 0.35
GRASS_SPREAD_MIN_HEIGHT_RATIO = 0.5
GRASS_SEED_COUNT = 200
GRASS_TALL_FRACTION = 0.45
GRASS_PATCH_RADIUS = 4
BOULDER_SEED_COUNT = 24
GRID_BOULDER_SPACING_X = 20
GRID_BOULDER_SPACING_Y = 5
FIRE_TEMPERATURE_FLICKER = 20
ADVENTURER_LIGHT_INTENSITY = 0.5


class World:
    def __init__(self, width: int = WORLD_SIZE, height: int = WORLD_SIZE) -> None:
        self.width = width
        self.height = height
        self.tiles: list[list[Tile]] = [[Tile() for _ in range(width)] for _ in range(height)]
        self.lighting = LightingState()
        self.temperature = TemperatureField(width, height)
        self.moisture = MoistureField(width, height)
        self.paused = False
        self._lighting_dirty = True
        self._dirty_tiles: set[tuple[int, int]] = set()
        self._seed_boulders()
        self._seed_adventurer()
        self._seed_creatures()
        self._seed_grass()
        self._refresh_lighting()

    def _seed_grass(self) -> None:
        placed = 0
        patch_centers = [
            (15, 18),
            (22, 32),
            (30, 22),
            (38, 35),
            (45, 18),
            (18, 42),
            (42, 42),
            (12, 28),
            (48, 30),
        ]
        for cx, cy in patch_centers:
            for dx in range(-GRASS_PATCH_RADIUS, GRASS_PATCH_RADIUS + 1):
                for dy in range(-GRASS_PATCH_RADIUS, GRASS_PATCH_RADIUS + 1):
                    if self._try_spawn_grass(cx + dx, cy + dy, self._random_grass_height()):
                        placed += 1

        attempts = 0
        max_attempts = GRASS_SEED_COUNT * 15
        while placed < GRASS_SEED_COUNT and attempts < max_attempts:
            attempts += 1
            x = random.randint(1, self.width - 2)
            y = random.randint(1, self.height - 2)
            if self._try_spawn_grass(x, y, self._random_grass_height()):
                placed += 1

    def _random_grass_height(self) -> float:
        if random.random() < GRASS_TALL_FRACTION:
            return random.uniform(1.0, 2.0)
        return random.uniform(0.1, 0.6)

    def _seed_creatures(self) -> None:
        center = self.width // 2 - 1
        for x, y in ((18, 30), (42, 30), (30, 42)):
            self.place_demon(x, y)
        for dx, dy in ((-4, 0), (4, 0), (0, -4), (0, 4), (-3, -3), (3, 3)):
            x, y = center + dx, center + dy
            if not self.in_bounds(x, y):
                continue
            if (x, y) == (center, center):
                continue
            if self._tile_blocks_passage(x, y):
                continue
            self.place_driad(x, y)

    def _seed_boulders(self) -> None:
        self._seed_random_boulders()
        self._seed_grid_boulders()

    def _seed_random_boulders(self) -> None:
        adventurer_x = self.width // 2 - 1
        adventurer_y = self.height // 2 - 1
        occupied: set[tuple[int, int]] = {(adventurer_x, adventurer_y)}
        placed = 0
        attempts = 0
        max_attempts = BOULDER_SEED_COUNT * 20
        while placed < BOULDER_SEED_COUNT and attempts < max_attempts:
            attempts += 1
            x = random.randint(0, self.width - 1)
            y = random.randint(0, self.height - 1)
            if (x, y) in occupied:
                continue
            self.place_boulder(x, y)
            occupied.add((x, y))
            placed += 1

    def _seed_grid_boulders(self) -> None:
        adventurer_x = self.width // 2 - 1
        adventurer_y = self.height // 2 - 1
        occupied = set(self.boulder_positions())
        occupied.add((adventurer_x, adventurer_y))

        for y in range(0, self.height, GRID_BOULDER_SPACING_Y):
            for x in range(0, self.width, GRID_BOULDER_SPACING_X):
                if (x, y) in occupied:
                    continue
                self.place_grid_boulder(x, y)

    def _seed_adventurer(self) -> None:
        center = self.width // 2 - 1
        self.place_fire(
            center,
            center,
            temperature=900.0,
            intensity=5.0,
            light_intensity=ADVENTURER_LIGHT_INTENSITY,
            persistent=True,
            char="इ",
        )

    def place_boulder(self, x: int, y: int) -> None:
        if not self.in_bounds(x, y):
            raise ValueError(f"Boulder out of bounds: ({x}, {y})")
        self.tiles[y][x].add(Boulder())
        self._mark_tile_dirty(x, y)
        self._mark_lighting_dirty()

    def place_grid_boulder(self, x: int, y: int) -> None:
        if not self.in_bounds(x, y):
            raise ValueError(f"Grid boulder out of bounds: ({x}, {y})")
        self.tiles[y][x].add(GridBoulder())
        self._mark_tile_dirty(x, y)
        self._mark_lighting_dirty()
        self._place_grid_boulder_glow(x, y)

    def _place_grid_boulder_glow(self, x: int, y: int) -> None:
        glow_y = y - 1
        if not self.in_bounds(x, glow_y):
            return
        adventurer_x = self.width // 2 - 1
        adventurer_y = self.height // 2 - 1
        if (x, glow_y) == (adventurer_x, adventurer_y):
            return
        if self._tile_has_fire(x, glow_y):
            return
        self.place_glow(x, glow_y)

    def place_fire(
        self,
        x: int,
        y: int,
        temperature: float = 900.0,
        intensity: float = 1.0,
        persistent: bool = False,
        burn_rounds: int = 1,
        char: str | None = None,
        light_intensity: float | None = None,
    ) -> Fire:
        if not self.in_bounds(x, y):
            raise ValueError(f"Fire out of bounds: ({x}, {y})")
        fire = Fire(
            temperature=temperature,
            intensity=intensity,
            light_intensity=light_intensity,
            persistent=persistent,
            burn_rounds=burn_rounds,
        )
        if char is not None:
            fire.char = char
        fire.sync_appearance()
        self.tiles[y][x].add(fire)
        self._mark_tile_dirty(x, y)
        self._mark_lighting_dirty()
        self.moisture.dry_tile(x, y)
        self._ignite_combustibles_at(x, y)
        return fire

    def _combustibles_at(self, x: int, y: int) -> list[GameObject]:
        return [
            obj
            for obj in self.tiles[y][x].objects
            if obj.combustible and not isinstance(obj, Fire)
        ]

    def _ignite_combustible(self, x: int, y: int, obj: GameObject) -> Fire:
        fuel = obj.combustion_fuel()
        burn_rounds = max(COMBUSTION_MIN_ROUNDS, int(fuel * COMBUSTION_ROUNDS_PER_FUEL))
        intensity = 0.6 + fuel * 1.4
        temperature = 500.0 + fuel * 450.0

        for existing in self.tiles[y][x].objects:
            if isinstance(existing, Fire) and not existing.persistent:
                existing.burn_rounds = max(existing.burn_rounds, burn_rounds)
                existing.intensity = max(existing.intensity, intensity)
                existing.temperature = max(existing.temperature, temperature)
                existing.sync_appearance()
                self._mark_tile_dirty(x, y)
                self._mark_lighting_dirty()
                return existing

        fire = Fire(
            temperature=temperature,
            intensity=intensity,
            persistent=False,
            burn_rounds=burn_rounds,
        )
        fire.sync_appearance()
        self.tiles[y][x].add(fire)
        self._mark_tile_dirty(x, y)
        self._mark_lighting_dirty()
        return fire

    def _spawn_ember(self, x: int, y: int) -> None:
        if any(
            isinstance(obj, Fire) and not obj.persistent
            for obj in self.tiles[y][x].objects
        ):
            return
        ember = Fire(temperature=600.0, intensity=0.4, persistent=False, burn_rounds=1)
        ember.sync_appearance()
        self.tiles[y][x].add(ember)
        self._mark_tile_dirty(x, y)
        self._mark_lighting_dirty()
        self.moisture.dry_tile(x, y)
        self._ignite_combustibles_at(x, y)

    def place_glow(
        self,
        x: int,
        y: int,
        intensity: float | None = None,
    ) -> Glow:
        if not self.in_bounds(x, y):
            raise ValueError(f"Glow out of bounds: ({x}, {y})")
        glow = Glow() if intensity is None else Glow(intensity=intensity)
        glow.sync_appearance()
        self.tiles[y][x].add(glow)
        self._mark_tile_dirty(x, y)
        self._mark_lighting_dirty()
        self.moisture.dry_tile(x, y)
        return glow

    def place_demon(
        self,
        x: int,
        y: int,
        intensity: float | None = None,
    ) -> Demon:
        if not self.in_bounds(x, y):
            raise ValueError(f"Demon out of bounds: ({x}, {y})")
        demon = Demon() if intensity is None else Demon(intensity=intensity)
        demon.move_cooldown = random.uniform(*CREATURE_MOVE_DELAYS)
        self.tiles[y][x].add(demon)
        self._mark_tile_dirty(x, y)
        self._mark_lighting_dirty()
        return demon

    def place_driad(
        self,
        x: int,
        y: int,
        intensity: float | None = None,
    ) -> Driad:
        if not self.in_bounds(x, y):
            raise ValueError(f"Driad out of bounds: ({x}, {y})")
        driad = Driad() if intensity is None else Driad(intensity=intensity)
        driad.move_cooldown = random.uniform(*CREATURE_MOVE_DELAYS)
        self.tiles[y][x].add(driad)
        self._mark_tile_dirty(x, y)
        self._mark_lighting_dirty()
        return driad

    def _can_spawn_grass(self, x: int, y: int) -> bool:
        if not self.in_bounds(x, y):
            return False
        if self._tile_has_grass(x, y):
            return False
        if self._tile_blocks_passage(x, y):
            return False
        if self._tile_has_fire(x, y):
            return False
        return True

    def _try_spawn_grass(self, x: int, y: int, height: float = 0.1) -> Grass | None:
        if not self._can_spawn_grass(x, y):
            return None
        grass = Grass(height=height)
        grass.sync_appearance(self._tile_moisture(x, y))
        self.tiles[y][x].add(grass)
        self._mark_tile_dirty(x, y)
        if grass.blocks_light:
            self._mark_lighting_dirty()
        return grass

    def place_grass(self, x: int, y: int, height: float = 0.1) -> Grass:
        if not self.in_bounds(x, y):
            raise ValueError(f"Grass out of bounds: ({x}, {y})")
        if self._tile_has_grass(x, y):
            raise ValueError(f"Grass already at: ({x}, {y})")
        grass = self._try_spawn_grass(x, y, height)
        assert grass is not None
        return grass

    def _tile_has_grass(self, x: int, y: int) -> bool:
        return any(isinstance(obj, Grass) for obj in self.tiles[y][x].objects)

    def _tile_moisture(self, x: int, y: int) -> float:
        return self.moisture.at(x, y)

    def _fire_tiles(self) -> list[tuple[int, int]]:
        tiles: list[tuple[int, int]] = []
        for y in range(self.height):
            for x in range(self.width):
                if self._tile_has_fire(x, y):
                    tiles.append((x, y))
        return tiles

    def _tile_has_fire(self, x: int, y: int) -> bool:
        return any(isinstance(obj, (Fire, Glow)) for obj in self.tiles[y][x].objects)

    def _tile_has_neighbor_fire(self, x: int, y: int) -> bool:
        for dx, dy in CARDINAL_DIRECTIONS:
            nx, ny = x + dx, y + dy
            if self.in_bounds(nx, ny) and self._tile_has_fire(nx, ny):
                return True
        return False

    def _ignite_combustibles_at(self, x: int, y: int) -> bool:
        if self.moisture.at(x, y) > MOISTURE_IGNITE_THRESHOLD:
            return False
        if not self._tile_has_fire(x, y):
            return False

        burned = False
        for obj in list(self._combustibles_at(x, y)):
            self._ignite_combustible(x, y, obj)
            self.tiles[y][x].remove(obj)
            self._mark_tile_dirty(x, y)
            burned = True

        return burned

    def _update_combustion(self) -> None:
        for y in range(self.height):
            for x in range(self.width):
                if self.moisture.at(x, y) > MOISTURE_IGNITE_THRESHOLD:
                    continue

                combustibles = self._combustibles_at(x, y)
                if not combustibles:
                    continue

                on_fire_tile = self._tile_has_fire(x, y)
                near_fire = on_fire_tile or self._tile_has_neighbor_fire(x, y)
                if not near_fire:
                    continue

                for obj in list(combustibles):
                    if on_fire_tile or random.random() <= COMBUSTION_SPREAD_CHANCE:
                        self._ignite_combustible(x, y, obj)
                        self.tiles[y][x].remove(obj)
                        self._mark_tile_dirty(x, y)
                        self.moisture.dry_tile(x, y)

    def in_bounds(self, x: int, y: int) -> bool:
        return 0 <= x < self.width and 0 <= y < self.height

    def tile(self, x: int, y: int) -> Tile:
        return self.tiles[y][x]

    def blocker_grid(self) -> list[list[bool]]:
        grid = [[False] * self.width for _ in range(self.height)]
        for y in range(self.height):
            for x in range(self.width):
                for obj in self.tiles[y][x].objects:
                    if obj.blocks_light:
                        grid[y][x] = True
        return grid

    def boulder_positions(self) -> list[tuple[int, int]]:
        positions: list[tuple[int, int]] = []
        for y in range(self.height):
            for x in range(self.width):
                for obj in self.tiles[y][x].objects:
                    if isinstance(obj, (Boulder, GridBoulder)):
                        positions.append((x, y))
        return positions

    def light_sources(self) -> list[tuple[LightEmitter, int, int]]:
        sources: list[tuple[LightEmitter, int, int]] = []
        for y in range(self.height):
            for x in range(self.width):
                for obj in self.tiles[y][x].objects:
                    if isinstance(obj, LightEmitter) and obj.effective_light_intensity() > 0:
                        sources.append((obj, x, y))
        return sources

    def heat_sources(self) -> list[tuple[float, float, int, int]]:
        """Heat injectors: (target_celsius, intensity, x, y)."""
        sources: list[tuple[float, float, int, int]] = []
        for y in range(self.height):
            for x in range(self.width):
                for obj in self.tiles[y][x].objects:
                    if isinstance(obj, HeatEmitter) and obj.intensity > 0:
                        sources.append((obj.temperature, obj.intensity, x, y))
        return sources

    def adventurer_at(self) -> tuple[Fire, int, int] | None:
        for y in range(self.height):
            for x in range(self.width):
                for obj in self.tiles[y][x].objects:
                    if isinstance(obj, Fire) and obj.persistent:
                        return obj, x, y
        return None

    def adventurer(self) -> Fire | None:
        found = self.adventurer_at()
        return found[0] if found else None

    def move_adventurer(self, dx: int, dy: int) -> bool:
        found = self.adventurer_at()
        if found is None:
            return False

        fire, x, y = found
        nx, ny = x + dx, y + dy
        if not self.in_bounds(nx, ny):
            return False
        if self._tile_blocks_passage(nx, ny):
            return False

        self.tiles[y][x].remove(fire)
        self._mark_tile_dirty(x, y)
        self._spawn_ember(x, y)
        self.tiles[ny][nx].add(fire)
        self._mark_tile_dirty(nx, ny)
        self.moisture.dry_tile(nx, ny)
        self._ignite_combustibles_at(nx, ny)
        self._mark_lighting_dirty()
        return True

    def _warmest_passage_neighbor(self, x: int, y: int) -> tuple[int, int] | None:
        current_temp = self.temperature.at(x, y)
        candidates: list[tuple[int, int, float]] = []

        for dx, dy in CARDINAL_DIRECTIONS:
            nx, ny = x + dx, y + dy
            if not self.in_bounds(nx, ny):
                continue
            if self._tile_blocks_passage(nx, ny):
                continue
            temp = self.temperature.at(nx, ny)
            if temp > current_temp:
                candidates.append((nx, ny, temp))

        if not candidates:
            return None

        best_temp = max(temp for _, _, temp in candidates)
        warmest = [(nx, ny) for nx, ny, temp in candidates if temp == best_temp]
        return random.choice(warmest)

    def _coolest_passage_neighbor(self, x: int, y: int) -> tuple[int, int] | None:
        current_temp = self.temperature.at(x, y)
        candidates: list[tuple[int, int, float]] = []

        for dx, dy in CARDINAL_DIRECTIONS:
            nx, ny = x + dx, y + dy
            if not self.in_bounds(nx, ny):
                continue
            if self._tile_blocks_passage(nx, ny):
                continue
            temp = self.temperature.at(nx, ny)
            if temp < current_temp:
                candidates.append((nx, ny, temp))

        if not candidates:
            return None

        best_temp = min(temp for _, _, temp in candidates)
        coolest = [(nx, ny) for nx, ny, temp in candidates if temp == best_temp]
        return random.choice(coolest)

    def _update_demons(self, dt: float) -> None:
        for y in range(self.height):
            for x in range(self.width):
                for demon in list(self.tiles[y][x].objects):
                    if not isinstance(demon, Demon):
                        continue

                    self.moisture.moisten_tile(x, y, demon.moisten_rate * dt)

                    demon.move_cooldown -= dt
                    if demon.move_cooldown > 0:
                        continue

                    demon.move_cooldown = random.uniform(*CREATURE_MOVE_DELAYS)
                    target = self._warmest_passage_neighbor(x, y)
                    if target is None:
                        continue

                    nx, ny = target
                    self.tiles[y][x].remove(demon)
                    self.tiles[ny][nx].add(demon)
                    self._mark_tile_dirty(x, y)
                    self._mark_tile_dirty(nx, ny)
                    self._mark_lighting_dirty()
                    self.moisture.moisten_tile(nx, ny, demon.moisten_rate * dt)

    def _update_driads(self, dt: float) -> None:
        for y in range(self.height):
            for x in range(self.width):
                for driad in list(self.tiles[y][x].objects):
                    if not isinstance(driad, Driad):
                        continue

                    self.moisture.moisten_tile(x, y, driad.moisten_rate * dt)
                    if random.random() <= driad.grass_seed_rate * dt:
                        self._try_spawn_grass(x, y)

                    driad.move_cooldown -= dt
                    if driad.move_cooldown > 0:
                        continue

                    driad.move_cooldown = random.uniform(*CREATURE_MOVE_DELAYS)
                    target = self._coolest_passage_neighbor(x, y)
                    if target is None:
                        continue

                    nx, ny = target
                    self.tiles[y][x].remove(driad)
                    self.tiles[ny][nx].add(driad)
                    self._mark_tile_dirty(x, y)
                    self._mark_tile_dirty(nx, ny)
                    self._mark_lighting_dirty()
                    self.moisture.moisten_tile(nx, ny, driad.moisten_rate * dt)
                    if random.random() <= driad.grass_seed_rate * dt:
                        self._try_spawn_grass(nx, ny)

    def _update_grass(self, dt: float) -> None:
        for y in range(self.height):
            for x in range(self.width):
                moisture = self._tile_moisture(x, y)
                for grass in self.tiles[y][x].objects:
                    if not isinstance(grass, Grass):
                        continue
                    if grass.height < grass.max_height:
                        grass.height = min(
                            grass.max_height,
                            grass.height + grass.growth_rate * dt,
                        )
                    self._sync_grass_appearance(grass, x, y, moisture)

                    if grass.height < grass.max_height * GRASS_SPREAD_MIN_HEIGHT_RATIO:
                        continue

                    for dx, dy in CARDINAL_DIRECTIONS:
                        if random.random() > GRASS_SPREAD_RATE * dt:
                            continue
                        self._try_spawn_grass(x + dx, y + dy)

    def _flicker_fires(self) -> None:
        for y in range(self.height):
            for x in range(self.width):
                for fire in list(self.tiles[y][x].objects):
                    if not isinstance(fire, Fire):
                        continue

                    delta = random.uniform(
                        -FIRE_TEMPERATURE_FLICKER,
                        FIRE_TEMPERATURE_FLICKER,
                    )
                    if not fire.apply_temperature_flicker(delta):
                        self.tiles[y][x].remove(fire)
                        self._mark_tile_dirty(x, y)
                        self._mark_lighting_dirty()
                        continue

                    self._mark_tile_dirty(x, y)
                    self._mark_lighting_dirty()

    def _update_fires(self) -> None:
        for y in range(self.height):
            for x in range(self.width):
                for fire in list(self.tiles[y][x].objects):
                    if not isinstance(fire, Fire) or fire.persistent:
                        continue
                    fire.burn_rounds -= 1
                    if fire.burn_rounds <= 0:
                        self.tiles[y][x].remove(fire)
                        self._mark_tile_dirty(x, y)
                        self._mark_lighting_dirty()

    def _mark_tile_dirty(self, x: int, y: int) -> None:
        if self.in_bounds(x, y):
            self._dirty_tiles.add((x, y))

    def take_dirty_tiles(self) -> set[tuple[int, int]]:
        dirty = self._dirty_tiles
        self._dirty_tiles = set()
        return dirty

    def _sync_grass_appearance(self, grass: Grass, x: int, y: int, moisture: float) -> None:
        old_char = grass.char
        old_fg = grass.fg
        old_blocks_light = grass.blocks_light
        grass.sync_appearance(moisture)
        if grass.char != old_char or grass.fg != old_fg:
            self._mark_tile_dirty(x, y)
        if grass.blocks_light != old_blocks_light:
            self._mark_lighting_dirty()

    def _mark_lighting_dirty(self) -> None:
        self._lighting_dirty = True

    def _refresh_lighting(self) -> None:
        old_brightness = self.lighting.brightness
        self.lighting.update(
            self.light_sources(),
            self.blocker_grid(),
            self.width,
            self.height,
        )
        if not old_brightness:
            for y in range(self.height):
                for x in range(self.width):
                    self._mark_tile_dirty(x, y)
            return

        for y in range(self.height):
            for x in range(self.width):
                old_b = old_brightness[y][x]
                new_b = self.lighting.brightness[y][x]
                old_visible = old_b >= VISIBILITY_THRESHOLD
                new_visible = new_b >= VISIBILITY_THRESHOLD
                if abs(new_b - old_b) > 1e-6 or old_visible != new_visible:
                    self._mark_tile_dirty(x, y)

    def _tile_blocks_passage(self, x: int, y: int) -> bool:
        for obj in self.tiles[y][x].objects:
            if obj.blocks_passage:
                return True
        return False

    def tick(self, dt: float) -> None:
        if self.paused:
            return
        self._flicker_fires()
        self.temperature.step(dt, self.heat_sources())
        self.moisture.step(dt, self._fire_tiles())
        self._update_combustion()
        self._update_fires()
        self._update_demons(dt)
        self._update_driads(dt)
        self._update_grass(dt)
        if self._lighting_dirty:
            self._refresh_lighting()
            self._lighting_dirty = False

    def refresh_lighting(self) -> None:
        self._refresh_lighting()

    def toggle_pause(self) -> None:
        self.paused = not self.paused
