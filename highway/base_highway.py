import sys
import os
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

import carla
import time
from common.sync_mode import CarlaSyncMode
from common.scenario_utils import spawn_ego_vehicle, spawn_npcs, cleanup, attach_lane_invasion_sensor
from common.sensor_config import attach_standard_sensors
from common.traffic_manager_setup import configure_tm
import json
import time
from common.scenario_utils import write_scenario_state

def run_highway_case(client, config, stop_event=None):
    world = client.load_world(config["map"])
    world.set_weather(getattr(carla.WeatherParameters, config["weather"]))
    bp_lib = world.get_blueprint_library()

    ego = spawn_ego_vehicle(world, bp_lib, config["ego_model"])
    tm = configure_tm(client, 8000, ego)
    npcs = spawn_npcs(world, bp_lib, tm, 8000, config["npc_count"])
    sensors = attach_standard_sensors(world, bp_lib, ego)
    attach_lane_invasion_sensor(world, ego)
    STATE_FILE = "results/scenario_state.json"

    # Save scenario state
    write_scenario_state(STATE_FILE, ego, sensors, tm_port=8000)
    
    spectator = world.get_spectator()
    start_time = time.time()

    with CarlaSyncMode(world):
        while time.time() - start_time < config["duration"]:
            # 🔹 Check stop_event
            if stop_event and stop_event.is_set():
                print("[INFO] Stop event detected. Ending scenario early.")
                break

            world.tick()

            # Update chase camera
            tf = ego.get_transform()
            fwd = tf.get_forward_vector()
            chase_loc = tf.location - carla.Location(x=fwd.x*8, y=fwd.y*8) + carla.Location(z=4)
            spectator.set_transform(carla.Transform(chase_loc, carla.Rotation(pitch=-15.0, yaw=tf.rotation.yaw)))

    # Clean up actors
    cleanup(sensors + npcs + [ego])


# import sys
# import os
# sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

# import carla
# import time
# from common.sync_mode import CarlaSyncMode
# from common.scenario_utils import spawn_ego_vehicle, spawn_npcs, cleanup
# from common.sensor_config import attach_standard_sensors
# from common.traffic_manager_setup import configure_tm
# import json
# import time
# from common.scenario_utils import write_scenario_state

# def run_highway_case(client, config, stop_event=None):
#     world = client.load_world(config["map"])
#     world.set_weather(getattr(carla.WeatherParameters, config["weather"]))
#     bp_lib = world.get_blueprint_library()

#     ego = spawn_ego_vehicle(world, bp_lib, config["ego_model"])
#     tm = configure_tm(client, 8000, ego)
#     npcs = spawn_npcs(world, bp_lib, tm, 8000, config["npc_count"])
#     sensors = attach_standard_sensors(world, bp_lib, ego)
#     STATE_FILE = "results/scenario_state.json"

#     # ... after ego and sensors created:
#     write_scenario_state(STATE_FILE, ego, sensors, tm_port=8000)
    
#     spectator = world.get_spectator()
#     start_time = time.time()

#     with CarlaSyncMode(world):
#         while time.time() - start_time < config["duration"]:
#             world.tick()
#             tf = ego.get_transform()
#             fwd = tf.get_forward_vector()
#             chase_loc = tf.location - carla.Location(x=fwd.x*8, y=fwd.y*8) + carla.Location(z=4)
#             spectator.set_transform(carla.Transform(chase_loc, carla.Rotation(pitch=-15.0, yaw=tf.rotation.yaw)))

#     cleanup(sensors + npcs + [ego])
