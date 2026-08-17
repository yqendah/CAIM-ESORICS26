# common/carla_context_manager.py

import os
import time
from common.carla_context import setup_world_and_vehicle


class CarlaContextManager:
    def __init__(self, state_file, host="127.0.0.1", port=2000, wait_interval=0.5):
        self.state_file = state_file
        self.host = host
        self.port = port
        self.wait_interval = wait_interval

        self.world = None
        self.ego_vehicle = None
        self.sensors = None

    def wait_for_state_file(self):
        print(f"[INFO] Waiting for state file: {self.state_file}")
        while not os.path.isfile(self.state_file):
            time.sleep(self.wait_interval)
        print("[OK] State file detected.")

    def setup_context(self):
        if not self.state_file or not os.path.exists(self.state_file):
            raise FileNotFoundError(f"[ERROR] Cannot setup context, state file missing: {self.state_file}")
        self.world, self.ego_vehicle, self.sensors = setup_world_and_vehicle(
            self.state_file, self.host, self.port
        )
        print(f"[OK] CARLA context initialized. Ego id={self.ego_vehicle.id}, Sensors={len(self.sensors)}")

    def ensure_ego_alive(self):
        if self.ego_vehicle is None or not hasattr(self.ego_vehicle, "id"):
            print("[WARN] Ego vehicle missing, reconnecting context...")
            self.setup_context()

    