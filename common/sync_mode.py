import carla

class CarlaSyncMode:
    """Context manager for synchronous CARLA simulation."""
    def __init__(self, world, fps=20.0):
        self.world = world
        self.delta_seconds = 1.0 / fps
        self._settings = None

    def __enter__(self):
        self._settings = self.world.get_settings()
        settings = carla.WorldSettings(
            synchronous_mode=True,
            no_rendering_mode=False,
            fixed_delta_seconds=self.delta_seconds
        )
        self.world.apply_settings(settings)
        return self

    def tick(self):
        return self.world.tick()

    def __exit__(self, exc_type, exc, tb):
        self.world.apply_settings(self._settings)
