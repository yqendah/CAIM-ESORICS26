# common/carla_context.py

import os
import json
import time
import carla


def read_state(path, timeout=20.0):
    """
    Read the CARLA simulation state file written by the scenario launcher.
    Retries until timeout (default 20s).
    """
    waited = 0.0
    while waited < timeout:
        if os.path.exists(path):
            with open(path, 'r') as f:
                return json.load(f)
        time.sleep(1.0)
        waited += 1.0
    raise FileNotFoundError(f"[ERROR] State file not found: {path}")


def connect_to_carla(host="127.0.0.1", port=2000, timeout=10.0):
    client = carla.Client(host, port)
    client.set_timeout(timeout)
    world = client.get_world()
    return client, world

def setup_world_and_vehicle(state_file, host="127.0.0.1", port=2000, wait_for_ego=True, timeout=60.0):
        import time

        state = read_state(state_file, timeout=timeout)
        ego_id = state.get("ego_id")
        sensor_ids = state.get("sensor_ids", [])
        tm_port = state.get("tm_port", 8000)

        client, world = connect_to_carla(host=host, port=port)

        start_time = time.time()
        ego_vehicle = None
        while True:
            ego_vehicle = world.get_actor(ego_id)
            if ego_vehicle is not None or not wait_for_ego:
                break
            if time.time() - start_time > timeout:
                raise RuntimeError(f"[ERROR] Ego vehicle not found (id={ego_id}) after {timeout}s. Scenario might not be running.")
            time.sleep(0.5)

        sensors = []
        for sid in sensor_ids:
            actor = world.get_actor(sid)
            if actor:
                sensors.append(actor)

        return world, ego_vehicle, sensors

# def setup_world_and_vehicle(state_file, host="127.0.0.1", port=2000):
#     """
#     Retrieve CARLA world, ego vehicle, and sensors from the state file.
#     Returns (world, ego_vehicle, sensors).
#     """
#     # print(f"[CARLA] Reading state file: {state_file}")
#     state = read_state(state_file, timeout=60.0)
#     ego_id = state.get("ego_id")
#     sensor_ids = state.get("sensor_ids", [])
#     tm_port = state.get("tm_port", 8000)

#     print("[CARLA] Connecting to CARLA...")
#     client, world = connect_to_carla(host=host, port=port)
#     print("[CARLA] Connected to CARLA.")

#     ego_vehicle = world.get_actor(ego_id)
#     if ego_vehicle is None:
#         raise RuntimeError(f"[ERROR] Ego vehicle not found (id={ego_id}). Scenario might not be running.")

#     sensors = []
#     for sid in sensor_ids:
#         try:
#             actor = world.get_actor(sid)
#             if actor:
#                 sensors.append(actor)
#         except Exception:
#             continue

#     print(f"[CARLA] Ego resolved (id={ego_vehicle.id}, type={ego_vehicle.type_id}) | Sensors: {len(sensors)}")
#     return world, ego_vehicle, sensors
