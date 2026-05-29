from dataclasses import dataclass


def _lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def _lerp_rgb(
    low: tuple[int, int, int],
    high: tuple[int, int, int],
    t: float,
) -> tuple[int, int, int]:
    t = max(0.0, min(1.0, t))
    return (
        int(_lerp(low[0], high[0], t)),
        int(_lerp(low[1], high[1], t)),
        int(_lerp(low[2], high[2], t)),
    )


def color_from_temperature(celsius: float) -> tuple[int, int, int]:
    """Map fire temperature to red -> warm white."""
    min_t, mid_t, max_t = 400.0, 750.0, 1100.0
    t = max(min_t, min(max_t, celsius))
    if t >= mid_t:
        return _lerp_rgb((255, 235, 215), (255, 255, 255), (t - mid_t) / (max_t - mid_t))
    return _lerp_rgb((180, 30, 0), (255, 235, 215), (t - min_t) / (mid_t - min_t))


def fire_light_color(celsius: float) -> tuple[int, int, int]:
    """Warm cast for tiles lit by fire."""
    return color_from_temperature(celsius)


def color_from_moisture(
    moisture: float,
    height: float,
    max_height: float,
    base: tuple[int, int, int],
) -> tuple[int, int, int]:
    """Tint grass from dry to lush using moisture and growth."""
    growth = _lerp_rgb((140, 130, 60), base, min(1.0, height / max_height))
    dry = (110, 100, 45)
    return _lerp_rgb(dry, growth, max(0.0, min(1.0, moisture)))


@dataclass
class GameObject:
    char: str = "?"
    fg: tuple[int, int, int] = (255, 255, 255)
    render_priority: int = 0
    blocks_light: bool = False
    blocks_passage: bool = False
    combustible: bool = False
    intensity: float = 0.0
    affected_by_wind: bool = False

    def sync_appearance(self) -> None:
        pass

    def combustion_fuel(self) -> float:
        """How much fire this object yields when it burns (0–1)."""
        return 0.0


@dataclass
class HeatEmitter(GameObject):
    """Injects heat into the temperature field via intensity + temperature."""
    temperature: float = 15.0


@dataclass
class LightEmitter(GameObject):
    """Makes nearby tiles visible via intensity."""
    light_intensity: float | None = None

    def effective_light_intensity(self) -> float:
        return self.intensity if self.light_intensity is None else self.light_intensity

    def is_directional(self) -> bool:
        return False

    def light_facing(self) -> tuple[int, int]:
        return (0, 1)

    def light_color(self) -> tuple[int, int, int]:
        return (255, 255, 255)

    def light_radius(self) -> float:
        return 6.0 + self.effective_light_intensity() * 18.0

    def brightness_at_distance(self, distance: float) -> float:
        intensity = self.effective_light_intensity()
        if intensity <= 0:
            return 0.0
        falloff = (1.0 + distance * 0.2) ** 2
        return min(1.0, intensity / falloff)


@dataclass
class Ground(GameObject):
    char: str = "░"
    fg: tuple[int, int, int] = (125, 125, 125)
    render_priority: int = -100


@dataclass
class Boulder(GameObject):
    char: str = "▓"
    fg: tuple[int, int, int] = (250, 250, 250)
    render_priority: int = 10
    blocks_light: bool = True
    blocks_passage: bool = True


@dataclass
class GridBoulder(GameObject):
    char: str = "█"
    fg: tuple[int, int, int] = (220, 220, 220)
    render_priority: int = 10
    blocks_light: bool = True
    blocks_passage: bool = True


@dataclass
class Glow(HeatEmitter, LightEmitter):
    """Warm flame above grid boulders — emits heat and light."""
    char: str = "*"
    render_priority: int = 20
    intensity: float = 0.05
    temperature: float = 800.0

    def sync_appearance(self) -> None:
        self.fg = color_from_temperature(self.temperature)

    def light_color(self) -> tuple[int, int, int]:
        return fire_light_color(self.temperature)


@dataclass
class Demon(LightEmitter):
    """Seeks warmth; emits light."""
    affected_by_wind: bool = True
    char: str = "९"
    fg: tuple[int, int, int] = (200, 140, 140)
    render_priority: int = 25
    blocks_passage: bool = True
    intensity: float = 0.15
    move_cooldown: float = 0.0
    moisten_rate: float = 0.9


@dataclass
class Driad(LightEmitter):
    """Avoids heat; moistens tiles and seeds grass."""
    affected_by_wind: bool = True
    char: str = "४"
    fg: tuple[int, int, int] = (100, 200, 120)
    render_priority: int = 25
    blocks_passage: bool = True
    intensity: float = 0.1
    move_cooldown: float = 0.0
    moisten_rate: float = 1.5
    grass_seed_rate: float = 0.2


@dataclass
class Grass(GameObject):
    """Vegetation that grows until max_height."""
    affected_by_wind: bool = True
    char: str = ","
    fg: tuple[int, int, int] = (120, 255, 0)
    render_priority: int = 5
    combustible: bool = True
    blocks_passage: bool = False
    blocks_light: bool = False
    height: float = 0.1
    max_height: float = 2.0
    growth_rate: float = 0.05
    base_color: tuple[int, int, int] = (180, 190, 100)

    def sync_appearance(self, moisture: float = 0.6) -> None:
        self.char = "\u0428" if self.height >= self.max_height * 0.5 else "u"
        self.fg = color_from_moisture(moisture, self.height, self.max_height, self.base_color)
        self.blocks_light = self.height >= self.max_height * 0.5
        self.blocks_passage = self.height >= self.max_height

    def combustion_fuel(self) -> float:
        return min(1.0, self.height / self.max_height)


@dataclass
class Fire(HeatEmitter, LightEmitter):
    affected_by_wind: bool = True
    char: str = "△"
    render_priority: int = 30
    blocks_passage: bool = True
    blocks_light: bool = False
    combustible: bool = False
    intensity: float = 5.0
    temperature: float = 900.0
    persistent: bool = False
    burn_rounds: int = 1

    def sync_appearance(self) -> None:
        self.fg = color_from_temperature(self.temperature)

    def apply_temperature_flicker(self, delta: float) -> bool:
        """Shift temperature and scale intensity proportionally. Returns False if extinguished."""
        old_temp = self.temperature
        self.temperature += delta
        if self.temperature <= 0:
            return False
        if old_temp > 0:
            ratio = self.temperature / old_temp
            self.intensity *= ratio
            if self.light_intensity is not None:
                self.light_intensity *= ratio
        self.sync_appearance()
        return True

    def light_color(self) -> tuple[int, int, int]:
        return fire_light_color(self.temperature)


ADVENTURER_MODES = ("fire", "beam", "off")


@dataclass
class Adventurer(HeatEmitter, LightEmitter):
    """Player character; fire mode heats, beam is directional light only."""
    affected_by_wind: bool = True
    char: str = "इ"
    render_priority: int = 30
    blocks_passage: bool = True
    blocks_light: bool = False
    mode: str = "fire"
    facing: tuple[int, int] = (0, -1)
    temperature: float = 900.0
    intensity: float = 5.0
    light_intensity: float | None = 1.0

    def sync_appearance(self) -> None:
        if self.mode == "beam":
            self.fg = (210, 230, 255)
        elif self.mode == "off":
            self.fg = (180, 180, 180)
        else:
            self.fg = color_from_temperature(self.temperature)

    def effective_light_intensity(self) -> float:
        if self.mode == "off":
            return 0.0
        if self.light_intensity is None:
            return self.intensity
        return self.light_intensity

    def emits_heat(self) -> bool:
        return self.mode == "fire" and self.intensity > 0

    def is_directional(self) -> bool:
        return self.mode == "beam"

    def light_facing(self) -> tuple[int, int]:
        return self.facing

    def light_radius(self) -> float:
        if self.mode == "beam":
            intensity = self.effective_light_intensity()
            return 8.0 + intensity * 28.0
        return super().light_radius()

    def light_color(self) -> tuple[int, int, int]:
        if self.mode == "beam":
            return (200, 220, 255)
        if self.mode == "off":
            return (255, 255, 255)
        return fire_light_color(self.temperature)
