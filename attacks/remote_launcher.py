import argparse
import time
import json
import os
import sys
import socket
import threading
import random
import traceback
import math
# ensure repo root (one level up) is on sys.path when run as module
root = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
if root not in sys.path:
    sys.path.insert(0, root)

import carla
from attacks.attack_manager import AttackManager
from common.carla_context import read_state, connect_to_carla, setup_world_and_vehicle

AVAILABLE = {
    '1': ('steering_override_attack', 'Steering override (bursty steer)'),
    '2': ('throttle_brake_injection_attack', 'Throttle/Brake injection (pulses)'),
    '3': ('gps_spoof_attack', 'GNSS spoof (biased coordinates)'),
    '4': ('sensor_blinding_dos_attack', 'Sensor DoS (destroy & respawn camera/LiDAR)'),
}

RISK_MONITOR_ADDR = ("127.0.0.1", 5005)

PRINT_LOCK = threading.Lock() 

_world = None
_ego = None
_sensors = []
active_progress_bars = []

STOP_LISTENER_PORT = 5006                # local listener for stop commands

def stop_listener(am: AttackManager):
    
    global active_progress_bars

    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind(("0.0.0.0", STOP_LISTENER_PORT))

    while True:
        data, addr = sock.recvfrom(4096)
        try:
            msg = json.loads(data.decode())
            if msg.get("event") == "attack_stopped":
                attack_name = msg.get("attack_name", "unknown")
                am.stop_all()

                for pb in list(active_progress_bars):
                    pb.stop()
                active_progress_bars.clear()

                feedback = json.dumps({
                    "event": "attack_stopped",
                    "attack_name": attack_name,
                    "timestamp": time.time()
                })
                send_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                send_sock.sendto(feedback.encode(), RISK_MONITOR_ADDR)
                send_sock.close()
                

        except Exception as e:
            with PRINT_LOCK:
                print(f"[LISTENER] Error parsing message: {e}")

def notify_risk_monitor(attack_name, world, ego_vehicle):
    try:

        attack_start_time = time.time()
        # Weather & road condition
        weather = world.get_weather()

        if weather.precipitation > 50.0:
            if getattr(weather, "precipitation_deposits", 0.0) > 0.0:
                road_condition = "slippery"
            else:
                road_condition = "wet"
        elif weather.precipitation > 5.0:
            road_condition = "damp"
        elif weather.precipitation == 0.0 and getattr(weather, "temperature", 0.0) < 0.0:
            road_condition = "icy"
        elif weather.precipitation == 0.0 and weather.cloudiness > 70.0:
            road_condition = "slightly_wet"
        else:
            road_condition = "dry"

        if weather.fog_density > 30.0:
            weather_type = "foggy"
        elif weather.precipitation > 50.0:
            weather_type = "rainy"
        elif weather.precipitation > 0.0:
            weather_type = "drizzling"
        elif weather.cloudiness > 50.0:
            weather_type = "overcast"
        elif weather.sun_altitude_angle > 20.0:
            weather_type = "sunny"
        else:
            weather_type = "clear"

        # Map / location type
        full_map_name = world.get_map().name
        map_short_name = full_map_name.split('/')[-1] 

        if any(t in map_short_name for t in ["Town10", "Town04"]):
            location_type = "highway"
        elif any(t in map_short_name for t in ["Town03", "Town06"]):
            location_type = "rural"
        else:
            location_type = "urban"

        # Traffic density
        all_vehicles = world.get_actors().filter("vehicle.*")
        ego_loc = ego_vehicle.get_location()

        nearby_vehicles = [
            v for v in all_vehicles
            if v.id != ego_vehicle.id and v.get_location().distance(ego_loc) < 50.0
        ]

        num_nearby = len(nearby_vehicles)
        if num_nearby < 3:
            traffic_density = "low"
        elif num_nearby < 8:
            traffic_density = "medium"
        else:
            traffic_density = "high"

        # Vehicle dynamics & control
        snapshot = world.get_snapshot()
        dt = max(getattr(snapshot.timestamp, "delta_seconds", 0.05), 1e-3)
        vel = ego_vehicle.get_velocity()
        control = ego_vehicle.get_control()
        transform = ego_vehicle.get_transform()
        forward_vector = transform.get_forward_vector()

        ang_vel = ego_vehicle.get_angular_velocity()

        speed_kmh = 3.6 * math.sqrt(vel.x**2 + vel.y**2 + vel.z**2)
        yaw_rate = ang_vel.z
        roll_rate = ang_vel.x
        pitch_rate = ang_vel.y

        steering_angle = control.steer

        steering_rate = ang_vel.z
        imu = getattr(ego_vehicle, 'imu_data', None)
        if imu:
            steering_rate = imu['gyro'].z
            longitudinal_acceleration = imu['accel'].x
        else:
            speed_vector = vel
            longitudinal_acceleration = speed_vector.x * forward_vector.x + \
                                        speed_vector.y * forward_vector.y + \
                                        speed_vector.z * forward_vector.z
        # current_steer = control.steer
        # prev_steer = getattr(ego_vehicle, "prev_steer", current_steer)
        # steering_rate = (current_steer - prev_steer) / dt
        # ego_vehicle.prev_steer = current_steer

         # Vehicle orientation

        speed_kmh = 3.6 * math.sqrt(vel.x**2 + vel.y**2 + vel.z**2)

        waypoint = world.get_map().get_waypoint(ego_loc, project_to_road=True, lane_type=carla.LaneType.Driving)
        lateral_deviation = ego_loc.distance(waypoint.transform.location)


         # Lane invasion count
        if not hasattr(ego_vehicle, "lane_invasion_count"):
            ego_vehicle.lane_invasion_count = 0
            # Spawn sensor if not already
            bp_library = world.get_blueprint_library()
            lane_bp = bp_library.find('sensor.other.lane_invasion')
            lane_sensor = world.spawn_actor(lane_bp, carla.Transform(), attach_to=ego_vehicle)
            lane_sensor.listen(lambda event: setattr(
                ego_vehicle, "lane_invasion_count",
                getattr(ego_vehicle, "lane_invasion_count", 0) + 1
            ))
            ego_vehicle.lane_invasion_sensor = lane_sensor

        lane_invasion_count = getattr(ego_vehicle, "lane_invasion_count", 0)

        #
        # # Distance from vehicle center to lane center
        # lateral_deviation = ego_loc.distance(waypoint.transform.location)

        rotation = transform.rotation
        roll_angle = rotation.roll
        pitch_angle = rotation.pitch
        yaw_angle = rotation.yaw

        # Acceleration
        prev_vel = getattr(ego_vehicle, "prev_velocity", vel)
        ax = (vel.x - prev_vel.x) / dt
        ay = (vel.y - prev_vel.y) / dt

        ego_vehicle.prev_velocity = vel

        longitudinal_acc = ax
        lateral_acc = ay

        # Heading & sideslip
        fwd = transform.get_forward_vector()
        vehicle_heading = math.atan2(fwd.y, fwd.x)
        velocity_heading = math.atan2(vel.y, vel.x)

        sideslip_angle = math.degrees(velocity_heading - vehicle_heading)

        lane_heading = getattr(ego_vehicle, "lane_heading", yaw_angle)
        heading_error = yaw_angle - lane_heading


        # Rollover / stability indicators
        g = 9.81
        com_height = getattr(ego_vehicle, "center_of_mass_height", 0.55)
        track_width = getattr(ego_vehicle, "track_width", 1.6)

        ltr = (lateral_acc * com_height) / (g * track_width)
        rollover_risk_index = min(abs(ltr), 1.0)

        wheel_lift_detected = abs(roll_angle) > 25.0 or abs(ltr) > 0.9


        # Flip counters (stateful)
        ego_vehicle.max_roll_angle = max(
            getattr(ego_vehicle, "max_roll_angle", 0.0),
            abs(roll_angle)
        )

        ego_vehicle.num_rollover_left = getattr(ego_vehicle, "num_rollover_left", 0)
        ego_vehicle.num_rollover_right = getattr(ego_vehicle, "num_rollover_right", 0)

        if roll_angle > 90.0:
            ego_vehicle.num_rollover_right += 1
        elif roll_angle < -90.0:
            ego_vehicle.num_rollover_left += 1

        # Time of day
        sim_seconds = getattr(snapshot.timestamp, "elapsed_seconds", 0.0) % 86400
        time_of_day = "day" if sim_seconds < 43200 else "night"

        # #   Attack semantics
        # ATTACK_TARGET_MAP = {
        #     "steering_override_attack": "control",
        #     "throttle_brake_injection_attack": "control",
        #     "sensor_blinding_dos_attack": "sensor",
        #     "gps_spoof_attack": "sensor"
        # }

        # active_attack_type = attack_name
        # attack_target_layer = ATTACK_TARGET_MAP.get(attack_name, sensor_layer)

        # attack_start_time = getattr(ego_vehicle, "attack_start_time", None)
        # attack_duration = 0.0 if attack_start_time is None else time.time() - attack_start_time

        # Attack semantics & Sensor layer
        ATTACK_TARGET_MAP = {
            "steering_override_attack": "control",
            "throttle_brake_injection_attack": "control",
            "sensor_blinding_dos_attack": "sensor",
            "gps_spoof_attack": "sensor"
        }

        sensor_layer = getattr(ego_vehicle, "sensor_layer", ATTACK_TARGET_MAP.get(attack_name, "any"))
        attack_target_layer = ATTACK_TARGET_MAP.get(attack_name, sensor_layer)

        # attack_start_time = getattr(ego_vehicle, "attack_start_time", None)
        attack_duration = 0.0 if attack_start_time is None else time.time() - attack_start_time

        if not sensor_layer:
            attack_sensor_map = {
                "steering_override_attack": ["steering"],
                "throttle_brake_injection_attack": ["control"],
                "sensor_blinding_dos_attack": ["camera"],
                "gps_spoof_attack": ["gps"]
            }
            sensor_layer = attack_sensor_map.get(attack_name, ["any"])[0]

        

        # Safety & perception indicators
        # min_obstacle_distance = getattr(ego_vehicle, "min_obstacle_distance", float("inf"))
        # time_to_collision = getattr(ego_vehicle, "time_to_collision", float("inf"))

        min_obstacle_distance = 150.0
        time_to_collision = 150.0
        all_vehicles = world.get_actors().filter("vehicle.*")
        
        for v in all_vehicles:
            if v.id == ego_vehicle.id: continue
            dist = ego_loc.distance(v.get_location())
            if dist < min_obstacle_distance:
                # Check if it's in front using forward vector
                fwd = transform.get_forward_vector()
                vec = v.get_location() - ego_loc
                if (fwd.x * vec.x + fwd.y * vec.y) > 0: # Dot product > 0 means in front
                    min_obstacle_distance = dist
                    # Simple TTC
                    rel_vel = vel.length() - v.get_velocity().length()
                    if rel_vel > 0.1:
                        time_to_collision = dist / rel_vel
        
        # IMU for high-precision physics
        imu = getattr(ego_vehicle, 'imu_data', None)
        if imu:
            yaw_rate = imu['gyro'].z
            lateral_acc = imu['accel'].y
            longitudinal_acceleration = imu['accel'].x
        else:
            yaw_rate = ego_vehicle.get_angular_velocity().z
            lateral_acc = 0.0 # Fallback
            accel_vec = carla.Vector3D(
                x=(vel.x - prev_vel.x) / dt,
                y=(vel.y - prev_vel.y) / dt,
                z=(vel.z - prev_vel.z) / dt
            )
            
            longitudinal_acceleration = (accel_vec.x * forward_vector.x + 
                                         accel_vec.y * forward_vector.y + 
                                         accel_vec.z * forward_vector.z)

        # min_obstacle_distance = getattr(ego_vehicle, "min_obstacle_distance", 100.0)
        # time_to_collision = getattr(ego_vehicle, "time_to_collision", 100.0)
        # lane_invasion_count = getattr(ego_vehicle, "lane_invasion_count", 0)

        min_obstacle_distance = get_min_obstacle_distance(ego_vehicle)
        time_to_collision = get_time_to_collision(ego_vehicle, min_obstacle_distance)

        waypoint = world.get_map().get_waypoint(ego_vehicle.get_location(), project_to_road=True)
        lateral_deviation = ego_vehicle.get_location().distance(waypoint.transform.location)

        # lane_invasion_count = getattr(ego_vehicle, "lane_invasion_count", 0)
        off_lane = getattr(ego_vehicle, "off_lane", False)
        collision_detected = getattr(ego_vehicle, "collision_detected", False)

        # System health
        vehicle_mode = getattr(ego_vehicle, "vehicle_mode", "autonomous")
        ecu_health = getattr(ego_vehicle, "ecu_health", 1.0)
        ecu_firmware_integrity = getattr(ego_vehicle, "ecu_firmware_integrity", 1.0)

        # Context payload
        context_payload = {
            "sensor_layer": sensor_layer,
            "active_attack_type": attack_name,
            "attack_target_layer": attack_target_layer,
            "attack_duration": round(attack_duration, 2),

            "weather_type": weather_type,"cloudiness": weather.cloudiness,
            "precipitation": weather.precipitation,
            "precipitation_deposits": getattr(weather, "precipitation_deposits", 0.0),
            "fog_density": getattr(weather, "fog_density", 0.0),
            "sun_altitude_angle": getattr(weather, "sun_altitude_angle", 0.0),
            "temperature": getattr(weather, "temperature", 20.0),
            "road_condition": road_condition,
            "time_of_day": time_of_day,
            "location_type": location_type,
            "traffic_density": traffic_density,

            "system_speed": round(speed_kmh, 2),
            "yaw_rate": yaw_rate,
            "steering_angle": steering_angle,
            "steering_rate": steering_rate,
            "lateral_deviation": lateral_deviation,
            "longitudinal_acceleration": round(longitudinal_acceleration, 4),

            "min_obstacle_distance": min_obstacle_distance,
            "time_to_collision": time_to_collision,
            "lane_invasion_count": lane_invasion_count,
            "off_lane": off_lane,
            "collision_detected": collision_detected,

            "vehicle_mode": vehicle_mode,
            "ecu_health": ecu_health,
            "ecu_firmware_integrity": ecu_firmware_integrity,

            "safety_critical_dynamics": {
                "roll_angle": roll_angle,
                "pitch_angle": pitch_angle,
                "roll_rate": roll_rate,
                "pitch_rate": pitch_rate,
                "lateral_acceleration": lateral_acc,
                "longitudinal_acceleration": longitudinal_acc,
                "sideslip_angle": sideslip_angle,
                "heading_error": heading_error,
                "rollover_risk_index": rollover_risk_index,
                "wheel_lift_detected": wheel_lift_detected,
                "num_rollover_left": ego_vehicle.num_rollover_left,
                "num_rollover_right": ego_vehicle.num_rollover_right,
                "max_roll_angle_observed": ego_vehicle.max_roll_angle,
                "center_of_mass": [getattr(ego_vehicle, "center_of_mass_x", 0.0),
                        getattr(ego_vehicle, "center_of_mass_y", 0.0)]
            }
        }

        # Send message
        msg = json.dumps({
            "event": "attack_started",
            "attack_name": attack_name,
            "timestamp": time.time(),
            "context": context_payload
        })

        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.sendto(msg.encode(), RISK_MONITOR_ADDR)
        sock.close()

    except Exception as e:
        with PRINT_LOCK:
            print(f"[WARN] Failed to notify Risk Monitor: {e}")
            traceback.print_exc()


def get_time_to_collision(ego_vehicle, min_obstacle_dist):
    # Get ego velocity in m/s
    v_ego = ego_vehicle.get_velocity()
    speed_ego = math.sqrt(v_ego.x**2 + v_ego.y**2 + v_ego.z**2)
    
    # If we are stationary, TTC is infinite (return a high default)
    if speed_ego < 0.1:
        return 100.0
    
    # Simple TTC assuming static obstacle
    # For a more complex version, subtract the forward velocity of the lead vehicle
    ttc = min_obstacle_dist / speed_ego
    return ttc

def get_min_obstacle_distance(ego_vehicle, max_range=150.0):
    world = ego_vehicle.get_world()
    ego_loc = ego_vehicle.get_location()
    ego_fwd = ego_vehicle.get_transform().get_forward_vector()
    
    min_dist = max_range
    actors = world.get_actors().filter('vehicle.*') # You can add 'walker.*' too
    
    for actor in actors:
        if actor.id == ego_vehicle.id:
            continue
        
        target_loc = actor.get_location()
        dist = ego_loc.distance(target_loc)
        
        if dist < min_dist:
            # Vector from ego to target
            vec_to_target = target_loc - ego_loc
            # Dot product to check if the actor is in front of us
            dot = vec_to_target.x * ego_fwd.x + vec_to_target.y * ego_fwd.y
            
            if dot > 0: # Actor is in front
                min_dist = dist
                
    return min_dist
# def notify_risk_monitor(attack_name, world, ego_vehicle):
#     try:
#         weather = world.get_weather()

#         if weather.precipitation > 50.0:
#             if getattr(weather, "precipitation_deposits", 0.0) > 0.0:
#                 road_condition = "slippery"
#             else:
#                 road_condition = "wet"
#         elif weather.precipitation > 5.0:
#             road_condition = "damp"
#         elif weather.precipitation == 0.0 and getattr(weather, "temperature", 0.0) < 0.0:
#             road_condition = "icy"
#         elif weather.precipitation == 0.0 and weather.cloudiness > 70.0:
#             road_condition = "slightly_wet"
#         else:
#             road_condition = "dry"

#         if weather.fog_density > 30.0:
#             weather_type = "foggy"
#         elif weather.precipitation > 50.0:
#             weather_type = "rainy"
#         elif weather.precipitation > 0.0:
#             weather_type = "drizzling"
#         elif weather.cloudiness > 50.0:
#             weather_type = "overcast"
#         elif weather.sun_altitude_angle > 20.0:
#             weather_type = "sunny"
#         else:
#             weather_type = "clear"

#         map_name = world.get_map().name.lower()
#         if "town10" in map_name or "town4" in map_name:
#             location_type = "highway"
#         elif "town3" in map_name or "town6" in map_name:
#             location_type = "rural"
#         else:
#             location_type = "urban"

#         all_vehicles = world.get_actors().filter('vehicle.*')
#         ego_loc = ego_vehicle.get_location()
#         nearby_vehicles = [
#             v for v in all_vehicles
#             if v.id != ego_vehicle.id and v.get_location().distance(ego_loc) < 50.0
#         ]
#         num_nearby = len(nearby_vehicles)
#         if num_nearby < 3:
#             traffic_density = "low"
#         elif num_nearby < 8:
#             traffic_density = "medium"
#         else:
#             traffic_density = "high"

#         vel = ego_vehicle.get_velocity()
#         speed_kmh = 3.6 * (vel.x**2 + vel.y**2 + vel.z**2) ** 0.5

#         snapshot = world.get_snapshot()
#         sim_seconds = getattr(snapshot.timestamp, "elapsed_seconds", 0.0) % 86400
#         time_of_day = "day" if sim_seconds < 43200 else "night"

#         location = "urban" if location_type in ["city", "urban"] else location_type

#         sensor_layer = getattr(ego_vehicle, "sensor_layer", None)

#         if not sensor_layer:
#             attack_sensor_map = {
#                 "steering_override_attack": ["steering", "fusion"],
#                 "throttle_brake_injection_attack": ["control"],
#                 "sensor_blinding_dos_attack": ["camera", "actuator"],
#                 "gps_spoof_attack": ["gps"]
#             }
#             possible_layers = attack_sensor_map.get(attack_name, ["any"])
            
#             sensor_layer = possible_layers[0] if possible_layers else "any"

#         print(f"[DEBUG] Using sensor_layer = {sensor_layer}")
        
#         context_payload = {
#             "sensor_layer": sensor_layer,
#             "weather_params": {
#                 "cloudiness": weather.cloudiness,
#                 "precipitation": weather.precipitation,
#                 "fog_density": weather.fog_density,
#                 "sun_altitude_angle": weather.sun_altitude_angle,
#                 "temperature": getattr(weather, "temperature", None),
#                 "precipitation_deposits": getattr(weather, "precipitation_deposits", None)
#             },
#             "weather_type": weather_type,
#             "road_condition": road_condition,
#             "location_type": location_type,
#             "traffic_density": traffic_density,
#             "system_speed": round(speed_kmh, 2),
#             "time_of_day": time_of_day,
#             "location": location
#         }

#         msg = json.dumps({
#             "event": "attack_started",
#             "attack_name": attack_name,
#             "timestamp": time.time(),
#             "context": context_payload,
#         })

#         sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
#         sock.sendto(msg.encode(), RISK_MONITOR_ADDR)
#         sock.close()

#         # with PRINT_LOCK:
#         #     print(f"[INFO] Sent real-time CARLA context to Risk Monitor for '{attack_name}':")

#     except Exception as e:
#         with PRINT_LOCK:
#             print(f"[WARN] Failed to notify Risk Monitor: {e}")
#             traceback.print_exc()  




def setup_attack_manager(state_file, host, port):
    global _world, _ego, _sensors

    # with PRINT_LOCK:
    #     print(f"[SETUP] Reading state file: {state_file}")

    world, ego, sensors = setup_world_and_vehicle(state_file, host, port)

    _world = world
    _ego = ego
    _sensors = sensors

    # with PRINT_LOCK:
    #     print("[SETUP] Connecting AttackManager to CARLA...")
    # Create AttackManager (it expects client, world, ego, sensors)
    client, _ = connect_to_carla(host=host, port=port)
    logfile = os.path.join("results", f"attack_log_{int(time.time())}.json")
    os.makedirs(os.path.dirname(logfile), exist_ok=True)

    def attack_logger(entry):
        try:
            with open(logfile, "a") as f:
                f.write(json.dumps(entry) + "\n")
        except Exception:
            pass

    am = AttackManager(client, world, ego, sensors=sensors, logger=attack_logger)

    try:
        state = read_state(state_file, timeout=1.0)
        tm_port = state.get("tm_port", None)
        if tm_port is not None:
            setattr(am, 'tm_port', tm_port)
    except Exception:
        # not critical
        pass

    with PRINT_LOCK:
        print("[SETUP] AttackManager ready.")
    return am


def get_world_and_ego():
    return _world, _ego


class ProgressBarThread:
    def __init__(self, name: str, duration: float, attack_thread: threading.Thread):
        self.name = name
        self.duration = max(float(duration), 0.1)
        self.attack_thread = attack_thread
        self._stop_event = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True, name=f"pb-{name}")
        self._start_time = None

    def start(self):
        self._start_time = time.time()
        self._thread.start()

    def stop(self):
        self._stop_event.set()
        if self._thread.is_alive():
            self._thread.join(timeout=0.5)

    def _run(self):
        last_print_len = 0
        while not self._stop_event.is_set():
            if self.attack_thread is not None and not self.attack_thread.is_alive():
                break
            elapsed = time.time() - self._start_time
            pct = min(100.0, (elapsed / self.duration) * 100.0)
            pct_int = int(pct)
            bar_len = 30
            filled = int((pct_int / 100.0) * bar_len)
            bar = '█' * filled + '-' * (bar_len - filled)
            txt = f"[RUNNING] {self.name}: |{bar}| {pct_int:3d}%"
            with PRINT_LOCK:
                print("\r" + txt + " " * max(0, last_print_len - len(txt)), end='', flush=True)
            last_print_len = len(txt)
            if pct_int >= 100:
                break
            time.sleep(0.25)

        with PRINT_LOCK:
            print()
            print(f"[DONE] {self.name} attack completed.")
        self._stop_event.set()


def print_main_menu():
    with PRINT_LOCK:
        print("\n[MAIN MENU]")
        print(" 1) Start")
        print(" 2) Stop")
        print(" 3) Status")
        print(" 4) New Scenario")
        print(" 5) Help")
        print(" 0) Exit")
        print("Enter your choice (0-5):")


def print_attack_list():
    with PRINT_LOCK:
        print("\n[ATTACKS]")
        for k, (m, desc) in AVAILABLE.items():
            print(f" {k}) {desc} -> {m}")
        print("Enter attack number to start, or 'b' to go back to main menu.")


def main():
    with PRINT_LOCK:
        print("Remote Attack Launcher")

    parser = argparse.ArgumentParser()
    parser.add_argument('--state', type=str, default="results/scenario_state.json",
                        help="Path to scenario_state.json")
    parser.add_argument('--host', type=str, default='127.0.0.1', help="CARLA host")
    parser.add_argument('--port', type=int, default=2000, help="CARLA port")
    args = parser.parse_args()

    # initial AttackManager creation
    try:
        am = setup_attack_manager(args.state, args.host, args.port)
    except Exception as e:
        with PRINT_LOCK:
            print(f"[ERROR] Failed to setup AttackManager: {e}")
            traceback.print_exc()
        return


    global active_progress_bars

    try:
        while True:
            print_main_menu()
            choice = input("> ").strip()

            if not choice.isdigit():
                with PRINT_LOCK:
                    print("[WARN] Please enter a number between 0 and 5.")
                continue
            choice_num = int(choice)

            # 0 Exit
            if choice_num == 0:
                with PRINT_LOCK:
                    print("[INFO] Stopping all attacks and exiting.")
                am.stop_all()
                for pb in active_progress_bars:
                    pb.stop()
                break

            # 1 Start
            if choice_num == 1:
                while True:
                    print_attack_list()
                    a_choice = input("> ").strip()
                    if a_choice.lower() == 'b':
                        break
                    if a_choice not in AVAILABLE:
                        with PRINT_LOCK:
                            print("[WARN] Unknown attack selection. Choose a valid number or 'b' to go back.")
                        continue

                    method_name = AVAILABLE[a_choice][0]
                    # default durations
                    duration = {
                        'steering_override_attack': 10.0,
                        'throttle_brake_injection_attack': 12.0,
                        'gps_spoof_attack': 15.0,
                        'sensor_blinding_dos_attack': 10.0
                    }.get(method_name, 10.0)

                    with PRINT_LOCK:
                        print(f"[INFO] Launching attack: {method_name} (duration={duration}s)")

                    # notify risk monitor (send context)
                    try:
                        notify_risk_monitor(method_name, world=am.world, ego_vehicle=am.ego)
                    except Exception as e:
                        with PRINT_LOCK:
                            print(f"[WARN] Could not send context to Risk Monitor: {e}")

                    # dispatch the attack (non-blocking); AttackManager methods are expected to return a thread
                    attack_thread = None
                    try:
                        if method_name == 'steering_override_attack':
                            attack_thread = am.steering_override_attack(start_after=1.0, duration=duration, magnitude=0.9)
                        elif method_name == 'throttle_brake_injection_attack':
                            attack_thread = am.throttle_brake_injection_attack(start_after=1.0, duration=duration)
                        elif method_name == 'gps_spoof_attack':
                            attack_thread = am.gps_spoof_attack(start_after=1.0, duration=duration, offset=(0.0006, -0.0004))
                        elif method_name == 'sensor_blinding_dos_attack':
                            attack_thread = am.sensor_blinding_dos_attack(sensor_type_substr='sensor.camera', start_after=1.0, duration=duration)
                        else:
                            with PRINT_LOCK:
                                print(f"[WARN] Unknown attack method: {method_name}")
                    except Exception as e:
                        with PRINT_LOCK:
                            print(f"[ERROR] Failed to start attack: {e}")
                            traceback.print_exc()
                        attack_thread = None

                    # spawn progress bar to follow thread
                    if attack_thread is not None:
                        pb = ProgressBarThread(name=method_name, duration=duration, attack_thread=attack_thread)
                        active_progress_bars.append(pb)
                        pb.start()

                        stop_listener_thread = threading.Thread(target=stop_listener, args=(am,), daemon=True)
                        stop_listener_thread.start()


                        def _watch(pb_inst):
                            while not pb_inst._stop_event.is_set():
                                time.sleep(0.2)
                            try:
                                active_progress_bars.remove(pb_inst)
                            except Exception:
                                pass
                        threading.Thread(target=_watch, args=(pb,), daemon=True).start()
                    
                    break  # return to main menu
                continue

            # 2 Stop -> stop all running attacks
            if choice_num == 2:
                with PRINT_LOCK:
                    print("[INFO] Stopping all attacks...")
                am.stop_all()
                for pb in list(active_progress_bars):
                    pb.stop()
                active_progress_bars.clear()
                continue

            # 3 Status
            if choice_num == 3:
                alive_names = [t.name for t in getattr(am, 'threads', []) if t.is_alive()]
                with PRINT_LOCK:
                    print("[INFO] Running attack threads:", alive_names)
                    print("[INFO] Active progress bars:", [pb.name for pb in active_progress_bars])
                continue

            # 4 New Scenario -> reload results/scenario_state.json and re-init AttackManager
            if choice_num == 4:
                with PRINT_LOCK:
                    print("[INFO] Checking for updated scenario state...")
                try:
                    am.stop_all()
                    for pb in list(active_progress_bars):
                        pb.stop()
                    active_progress_bars.clear()

                    # reinitialize AttackManager reading same path (content may have changed)
                    am = setup_attack_manager(args.state, args.host, args.port)
                    with PRINT_LOCK:
                        print("[SUCCESS] New scenario loaded and AttackManager reinitialized.")
                except Exception as e:
                    with PRINT_LOCK:
                        print(f"[ERROR] Failed to refresh scenario state: {e}")
                        traceback.print_exc()
                continue

            # 5 Help
            if choice_num == 5:
                with PRINT_LOCK:
                    print_main_menu()
                continue

            with PRINT_LOCK:
                print("[WARN] Invalid selection. Enter a number between 0 and 5.")

    except (KeyboardInterrupt, EOFError):
        with PRINT_LOCK:
            print("\n[INFO] Interrupted. Stopping all attacks...")
        try:
            am.stop_all()
        except Exception:
            pass
        for pb in list(active_progress_bars):
            pb.stop()

    # final cleanup
    for pb in list(active_progress_bars):
        pb.stop()
    time.sleep(0.1)
    with PRINT_LOCK:
        print("[INFO] Exiting launcher.")


if __name__ == "__main__":
    main()
