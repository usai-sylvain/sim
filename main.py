import sys
import time

from rich.console import Console
from rich.live import Live

from engine.world import World
from render.terminal import TerminalRenderer, terminal_viewport

FPS = 20


def _configure_stdout() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")


def read_key_nonblocking() -> str | None:
    if sys.platform == "win32":
        import msvcrt

        if msvcrt.kbhit():
            key = msvcrt.getwch()
            if key in ("\x00", "\xe0"):
                msvcrt.getwch()
                return None
            return key.lower()
        return None

    import select

    if select.select([sys.stdin], [], [], 0)[0]:
        return sys.stdin.read(1).lower()
    return None


def main() -> None:
    _configure_stdout()
    world = World()
    renderer = TerminalRenderer()
    console = Console(force_terminal=True)
    frame_time = 1.0 / FPS
    viewport = terminal_viewport(world)

    with Live(console=console, refresh_per_second=FPS, screen=True) as live:
        while True:
            key = read_key_nonblocking()
            if key == " ":
                world.toggle_pause()
            elif key == "x":
                break
            elif key == "z":
                world.move_adventurer(0, -1)
            elif key == "q":
                world.move_adventurer(-1, 0)
            elif key == "s":
                world.move_adventurer(0, 1)
            elif key == "d":
                world.move_adventurer(1, 0)
            elif key == "t":
                world.toggle_adventurer_light()

            if not world.paused:
                world.tick(frame_time)

            viewport = terminal_viewport(world)
            live.update(renderer.render_frame(world, viewport))
            time.sleep(frame_time)


if __name__ == "__main__":
    main()
