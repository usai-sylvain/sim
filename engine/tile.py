from engine.objects import GameObject, Ground


class Tile:
    def __init__(self) -> None:
        self.objects: list[GameObject] = [Ground()]

    def add(self, obj: GameObject) -> None:
        self.objects.append(obj)

    def remove(self, obj: GameObject) -> None:
        if obj in self.objects:
            self.objects.remove(obj)

    def objects_for_render(self) -> list[GameObject]:
        return sorted(self.objects, key=lambda obj: obj.render_priority)

    @property
    def ground(self) -> Ground:
        for obj in self.objects:
            if isinstance(obj, Ground):
                return obj
        return Ground()
