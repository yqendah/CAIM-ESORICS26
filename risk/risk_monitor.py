#!/usr/bin/env python3
import json
import time
import socket
import threading
import signal
import sys
import os
from datetime import datetime
import pandas as pd  
import math
from typing import List, Dict, Any
import csv
import carla

from risk.mitigations import MitigationManager
from common.carla_context import setup_world_and_vehicle
from common.carla_context_manager import CarlaContextManager

class RiskMonitor:
    world = None
    ego_vehicle = None

    def __init__(self,
             scenario_file='damage_scenarios.json',
             mitigation_file='mitigation.json',
             learning_file='dli.json',
             listen_port=5005,
             context_log_dir="results/context/logs/test",
             log_period=0.1,
             state_file=None,
             carla_host="127.0.0.1",
             carla_port=2000,
             wait_for_ego=True ):
        
        self.log_period = log_period
        self.context_log_dir = context_log_dir
        self.state_file = state_file
        self.system_feasibility = 2.0
        self.system_impact = 0.0
        self.system_risk = 2.0
        self.listen_port = listen_port
        self.wait_for_ego = wait_for_ego

        base_dir = os.path.dirname(os.path.abspath(__file__))
        scenario_path = os.path.join(base_dir, scenario_file)
        mitigation_path = os.path.join(base_dir, mitigation_file)
        learning_path = os.path.join(base_dir, learning_file)

        try:
            self.damage_scenarios_list = self.load_damage_scenarios(scenario_path)
            self.damage_scenarios_list = self.damage_scenarios_list.values()
            self.damage_scenarios = {ds['id']: ds for ds in self.damage_scenarios_list}
            print(f"[INFO] Damage scenario list loaded.")
        except FileNotFoundError:
            print(f"[WARN] Damage scenarios file not found: {scenario_path}. Using empty list.")
            self.damage_scenarios = {}

        try:
            self.mitigations_list = self.load_mitigation_actions(mitigation_path)
            self.mitigations = {m['id']: m for m in self.mitigations_list}
            print(f"[INFO] Mitigation actions loaded.")
        except FileNotFoundError:
            print(f"[WARN] Mitigation file not found: {mitigation_path}. Using empty list.")
            self.mitigations = {}

        try:
            self.learning_data = self.load_json(learning_path)
        except FileNotFoundError:
            print(f"[WARN] Learning file not found: {learning_path}. Initializing empty learning data.")
            self.learning_data = {
                "last_update": None,
                "scenario_weights": {},
                "mitigation_effectiveness": {},
                "attack_history": []
            }
        self.learning_path = learning_path

        if not self.state_file:
            raise ValueError("[ERROR] state_file must be provided to RiskMonitor")

        self.carla_manager = CarlaContextManager(
            state_file=self.state_file,
            host=carla_host,
            port=carla_port
        )

        print("[INFO] Waiting for scenario state file and ego vehicle...")
        self.carla_manager.wait_for_state_file()
        self.carla_manager.setup_context()
        self.world = self.carla_manager.world
        self.ego_vehicle = self.carla_manager.ego_vehicle
        self.sensors = self.carla_manager.sensors

        self.active_attack = None
        self.context = self._get_initial_context()
        self._stop_event = threading.Event()
        self._listener_thread = None
        self._sock = None
        self.mitigation_manager = None
        self.attack_name = None
        self.impact_state = {}
+
        self.passenger_safety_bounds = {'fatal': 0.4, 'seriously injured': 0.2, 'slightly injured': 0.134, 'none': 0.1}
        self.operational_limitation_bounds = {'massive': 0.3, 'high': 0.15, 'medium': 0.1, 'low': 0.085, 'none': 0.075}
        self.financial_loss_bounds = {'$10M+': 0.2, '$10K-$10M': 0.15, '$0-$10K': 0.1, 'none': 0.05}
        self.privacy_bounds = {'severe': 0.1, 'moderate': 0.075, 'minor': 0.05, 'none': 0.025}

        self.impact_bounds = {
            'passenger_safety': self.passenger_safety_bounds,
            'operational_limitation': self.operational_limitation_bounds,
            'financial_loss': self.financial_loss_bounds,
            'privacy': self.privacy_bounds
        }

        self.selected_scenarios_current_attack = set()

        print("[INFO] Risk Monitor initialized.")
        print("[INFO] Listening for attack notifications ...")

    def load_json(self, file_path):
        if not os.path.exists(file_path):
            raise FileNotFoundError(f"Damage scenarios file not found: {file_path}")
        
        with open(file_path, 'r') as f:
            return json.load(f)

    def load_damage_scenarios(self, file_path):
        if not os.path.exists(file_path):
            raise FileNotFoundError(f"Damage scenarios file not found: {file_path}")

        with open(file_path, 'r') as f:
            scenarios = json.load(f)

        required_fields = [
            "id", "name", "description", "impact_factors",
            "context_profile", "threshold_time",
            "severity_level", "detection_confidence", "linked_mitigations"
        ]

        context_root_fields = [
            "sensor_layer", "active_attack_type", "attack_target_layer", "attack_duration",
            "weather_type", "road_condition", "time_of_day", "location_type",
            "traffic_density", "vehicle_mode", "system_speed", "yaw_rate", 
            "steering_angle", "steering_rate", "lateral_deviation", 
            "longitudinal_acceleration", "min_obstacle_distance", 
            "time_to_collision", "lane_invasion_count", "off_lane", "collision_detected"
        ]

        for ds in scenarios:
            for field in required_fields:
                if field not in ds:
                    raise ValueError(f"Scenario missing metadata field '{field}': {ds.get('id')}")

            ctx = ds["context_profile"]

            for field in context_root_fields:
                if field not in ctx:
                    if field in ["off_lane", "collision_detected"]:
                        ctx[field] = False
                    elif isinstance(field, str) and ("speed" in field or "rate" in field or "deviation" in field or "distance" in field or "collision" in field or "count" in field or "acceleration" in field or "angle" in field):
                        ctx[field] = [0.0, 0.0]
                    else:
                        ctx[field] = "any"

            if "weather_params" not in ctx:
                ctx["weather_params"] = {}
            
            weather_defaults = {
                "cloudiness": [0.0, 0.0], "precipitation": [0.0, 0.0],
                "fog_density": [0.0, 0.0], "sun_altitude_angle": [0.0, 0.0],
                "temperature": [0.0, 0.0], "precipitation_deposits": [0.0, 0.0]
            }
            for w_key, w_val in weather_defaults.items():
                if w_key in ctx and w_key not in ctx["weather_params"]:
                    ctx["weather_params"][w_key] = ctx.pop(w_key)
                if w_key not in ctx["weather_params"]:
                    ctx["weather_params"][w_key] = w_val

            if "safety_critical_dynamics" not in ctx:
                ctx["safety_critical_dynamics"] = {}

            safety_defaults = {
                "yaw_rate": [0.0, 0.0], "steering_angle": [0.0, 0.0],
                "steering_rate": [0.0, 0.0], "lateral_deviation": [0.0, 0.0],
                "longitudinal_acceleration": [0.0, 0.0], "center_of_mass": [0.0, 0.0],
                "heading_error": [0.0, 0.0], "roll_angle": [0.0, 0.0],
                "pitch_angle": [0.0, 0.0], "roll_rate": [0.0, 0.0], "pitch_rate": [0.0, 0.0]
            }
            for s_key, s_val in safety_defaults.items():
                if s_key not in ctx["safety_critical_dynamics"]:
                    ctx["safety_critical_dynamics"][s_key] = s_val

            self._ensure_ranges(ctx)
            self._ensure_ranges(ctx["weather_params"])
            self._ensure_ranges(ctx["safety_critical_dynamics"])

        return {ds["id"]: ds for ds in scenarios}

    def _ensure_ranges(self, target_dict):
        for key, value in target_dict.items():
            if isinstance(value, (int, float)):
                target_dict[key] = [float(value), float(value)]


    def load_mitigation_actions(self, file_path: str) -> List[Dict[str, Any]]:
        if not os.path.exists(file_path):
            raise FileNotFoundError(f"Mitigation actions file not found: {file_path}")
        
        with open(file_path, 'r') as f:
            mitigations = json.load(f)
        
        required_fields = [
            "id",
            "name",
            "description",
            "type",
            "activation_conditions",
            "contextual_parameters",
            "operational_metrics",
            "expected_effect",
            "associated_components",
            "recovery_actions"
        ]

        context_required_fields = [
            "sensor_layer",
            "active_attack_type",
            "attack_target_layer",
            "attack_duration",
            "vehicle_mode",
            "weather_params",
            "weather_type",
            "road_condition",
            "time_of_day",
            "location_type",
            "traffic_density",
            "system_speed",
            "yaw_rate",
            "steering_angle",
            "steering_rate",
            "lateral_deviation",
            "min_obstacle_distance",
            "time_to_collision",
            "lane_invasion_count",
            "longitudinal_acceleration",
            "lateral_acceleration",
            "roll_angle",
            "pitch_angle",
            "roll_rate",
            "pitch_rate",
            "sideslip_angle",
            "heading_error",
            "rollover_risk_index",
            "wheel_lift_detected",
            "num_rollover_left",
            "num_rollover_right",
            "max_roll_angle_observed"
        ]

        weather_required_fields = [
            "cloudiness",
            "precipitation",
            "fog_density",
            "sun_altitude_angle",
            "temperature",
            "precipitation_deposits"
        ]
        
        for m in mitigations:
            mitigation_id = m.get("id", "<unknown>")
            
            for field in required_fields:
                if field not in m:
                    raise ValueError(f"[Mitigation '{mitigation_id}'] Missing required field: '{field}'")
            
            context = m["contextual_parameters"]
            for c_field in context_required_fields:
                if c_field not in context:
                    raise ValueError(f"[Mitigation '{mitigation_id}'] Context missing required field: '{c_field}'")
            
            weather = context.get("weather_params", {})
            for w_field in weather_required_fields:
                if w_field not in weather:
                    raise ValueError(f"[Mitigation '{mitigation_id}'] Weather parameters missing required field: '{w_field}'")
                
                val = weather[w_field]
                if not (isinstance(val, (list, tuple)) and len(val) == 2 and all(isinstance(v, (int, float)) for v in val)):
                    raise ValueError(f"[Mitigation '{mitigation_id}'] Weather parameter '{w_field}' must be a list/tuple of 2 numbers")
            
            min_speed = context.get("system_speed_min")
            max_speed = context.get("system_speed_max")
            if not isinstance(min_speed, (int, float)) or not isinstance(max_speed, (int, float)):
                raise ValueError(f"[Mitigation '{mitigation_id}'] 'system_speed_min/max' must be numeric")
            if min_speed < 0 or max_speed <= min_speed:
                raise ValueError(f"[Mitigation '{mitigation_id}'] Invalid system speed range: min={min_speed}, max={max_speed}")
            
            if not isinstance(m.get("activation_conditions", {}), dict):
                raise ValueError(f"[Mitigation '{mitigation_id}'] 'activation_conditions' must be a dictionary")
            if not isinstance(m.get("operational_metrics", {}), dict):
                raise ValueError(f"[Mitigation '{mitigation_id}'] 'operational_metrics' must be a dictionary")
            if not isinstance(m.get("associated_components", []), list):
                raise ValueError(f"[Mitigation '{mitigation_id}'] 'associated_components' must be a list")
            if not isinstance(m.get("recovery_actions", []), list):
                raise ValueError(f"[Mitigation '{mitigation_id}'] 'recovery_actions' must be a list")
        
        return mitigations
   
    def _get_initial_context(self):
        return {
            # Sensor & attack semantics
            "sensor_layer": None,                  # camera, lidar, radar, gps, control
            "active_attack_type": None,            # e.g., steering_override_attack
            "attack_target_layer": None,           # sensor, control, comm
            "attack_duration": 0.0,                # seconds since attack start

            # Weather & environment
            "weather_params": {
                "cloudiness": 0.0,
                "precipitation": 0.0,
                "fog_density": 0.0,
                "sun_altitude_angle": 0.0,
                "temperature": 20.0,
                "precipitation_deposits": 0.0
            },
            "weather_type": "sunny",                # sunny, foggy, rainy, overcast
            "road_condition": "dry",                # dry, wet, damp, icy, slippery
            "time_of_day": "day",                   # day, night
            "location_type": "urban",               # urban, highway, rural
            "traffic_density": "medium",            # low, medium, high

            # Safety & perception indicators
            "time_to_collision": float("inf"),      # seconds
            "lane_invasion_count": 0,               # count
            "off_lane": False,                      # bool
            "collision_detected": False,            # bool

            # System health
            "vehicle_mode": "autonomous",            # autonomous, manual, fallback
            "ecu_health": 1.0,                      # [0,1]
            "ecu_firmware_integrity": 1.0,           # [0,1]

            # Safety-critical vehicle dynamics
            "safety_critical_dynamics": {
                # Vehicle attitude
                "roll_angle": 0.0,                  # deg
                "pitch_angle": 0.0,                 # deg
                "roll_rate": 0.0,                   # rad/s
                "pitch_rate": 0.0,                  # rad/s

                # Vehicle dynamics (basic)
                "system_speed": 0.0,                    # km/h
                "yaw_rate": 0.0,                        # rad/s
                "steering_angle": 0.0,                  # normalized or rad (implementation-defined)
                "steering_rate": 0.0,                   # rad/s
                "lateral_deviation": 0.0,               # m from lane center
                "min_obstacle_distance": float("inf"),  # meters

                # Accelerations
                "lateral_acceleration": 0.0,        # m/s^2
                "longitudinal_acceleration": 0.0,   # m/s^2

                # Stability & path following
                "sideslip_angle": 0.0,              # deg
                "heading_error": 0.0,               # deg (vehicle vs lane)

                # Rollover & extreme dynamics
                "rollover_risk_index": 0.0,         # [0,1] normalized
                "wheel_lift_detected": False,       # bool

                # Flip / extreme event counters
                "center_of_mass": [0.0, 0.0],
                "num_rollover_left": 0,             # count
                "num_rollover_right": 0,            # count
                "max_roll_angle_observed": 0.0,       # deg
                
            }
        }

    def flatten_dict(self, d, parent_key="", sep="."):
        items = {}
        for k, v in d.items():
            new_key = f"{parent_key}{sep}{k}" if parent_key else k
            if isinstance(v, dict):
                items.update(self.flatten_dict(v, new_key, sep))
            else:
                items[new_key] = v
        return items

    def log_context_parameters(self, timestamp=None):
        timestamp = timestamp or time.time()
        context_payload = self.extract_context()
        flat_ctx = self.flatten_dict(context_payload)

        for param, value in flat_ctx.items():
            file_path = os.path.join(self.context_log_dir, f"{param}.csv")
            file_exists = os.path.isfile(file_path)
            try:
                with open(file_path, "a", newline="") as f:
                    writer = csv.writer(f)
                    if not file_exists:
                        writer.writerow(["timestamp", "value"])
                    writer.writerow([timestamp, value])
            except Exception as e:
                print(f"[WARN] Error logging context: {e}")


    def extract_context(self):

        world = self.world
        ego = self.ego_vehicle
        context = {}

        # Vehicle location
        ego_loc = ego.get_location()
        waypoint = world.get_map().get_waypoint(ego_loc, project_to_road=True, lane_type=carla.LaneType.Driving)
        lateral_deviation = ego_loc.distance(waypoint.transform.location)
        context["lateral_deviation"] = lateral_deviation

        # --- Nearby vehicles & traffic density ---
        all_vehicles = world.get_actors().filter("vehicle.*")
        nearby_vehicles = [v for v in all_vehicles if v.id != ego.id and v.get_location().distance(ego_loc) < 50.0]
        num_nearby = len(nearby_vehicles)
        if num_nearby < 3:
            traffic_density = "low"
        elif num_nearby < 8:
            traffic_density = "medium"
        else:
            traffic_density = "high"
        context["traffic_density"] = traffic_density

        # Vehicle dynamics & control
        vel = ego.get_velocity()
        control = ego.get_control()
        transform = ego.get_transform()
        forward_vector = transform.get_forward_vector()
        ang_vel = ego.get_angular_velocity()
        snapshot = world.get_snapshot()
        dt = max(getattr(snapshot.timestamp, "delta_seconds", 0.05), 1e-3)

        # Speed and rates
        speed_kmh = 3.6 * math.sqrt(vel.x**2 + vel.y**2 + vel.z**2)
        yaw_rate = ang_vel.z
        roll_rate = ang_vel.x
        pitch_rate = ang_vel.y
        steering_angle = control.steer

        # IMU override if available
        imu = getattr(ego, "imu_data", None)
        if imu:
            yaw_rate = imu["gyro"].z
            longitudinal_acc = imu["accel"].x
            lateral_acc = imu["accel"].y
            steering_rate = yaw_rate
        else:
            longitudinal_acc = vel.x * forward_vector.x + vel.y * forward_vector.y + vel.z * forward_vector.z
            lateral_acc = (vel.y - getattr(ego, "prev_velocity", vel).y) / dt
            steering_rate = yaw_rate

        # Store current velocity for next tick
        ego.prev_velocity = vel

        # Orientation
        rotation = transform.rotation
        roll_angle = rotation.roll
        pitch_angle = rotation.pitch
        yaw_angle = rotation.yaw

        # Heading & sideslip
        vehicle_heading = math.atan2(forward_vector.y, forward_vector.x)
        velocity_heading = math.atan2(vel.y, vel.x)
        sideslip_angle = math.degrees(velocity_heading - vehicle_heading)

        # Lane heading error
        lane_heading = getattr(ego, "lane_heading", yaw_angle)
        heading_error = yaw_angle - lane_heading

        # Rollover & stability
        g = 9.81
        com_height = getattr(ego, "center_of_mass_height", 0.55)
        track_width = getattr(ego, "track_width", 1.6)
        ltr = (lateral_acc * com_height) / (g * track_width)
        rollover_risk_index = min(abs(ltr), 1.0)
        wheel_lift_detected = abs(roll_angle) > 25.0 or abs(ltr) > 0.9

        # Flip counters
        ego.max_roll_angle = max(getattr(ego, "max_roll_angle", 0.0), abs(roll_angle))
        ego.num_rollover_left = getattr(ego, "num_rollover_left", 0)
        ego.num_rollover_right = getattr(ego, "num_rollover_right", 0)
        if roll_angle > 90.0:
            ego.num_rollover_right += 1
        elif roll_angle < -90.0:
            ego.num_rollover_left += 1

        # Obstacles & collision
        min_obstacle_distance = 150.0
        time_to_collision = 150.0
        for v in all_vehicles:
            if v.id == ego.id:
                continue
            dist = ego_loc.distance(v.get_location())
            if dist < min_obstacle_distance:
                vec = v.get_location() - ego_loc
                if forward_vector.x * vec.x + forward_vector.y * vec.y > 0:  # in front
                    min_obstacle_distance = dist
                    rel_vel = vel.length() - v.get_velocity().length()
                    if rel_vel > 0.1:
                        time_to_collision = dist / rel_vel

        # Lane invasion
        if not hasattr(ego, "lane_invasion_count"):
            ego.lane_invasion_count = 0
            # spawn lane invasion sensor if needed
            bp_library = world.get_blueprint_library()
            lane_bp = bp_library.find("sensor.other.lane_invasion")
            lane_sensor = world.spawn_actor(lane_bp, carla.Transform(), attach_to=ego)
            lane_sensor.listen(lambda event: setattr(ego, "lane_invasion_count", getattr(ego, "lane_invasion_count", 0) + 1))
            ego.lane_invasion_sensor = lane_sensor

        lane_invasion_count = getattr(ego, "lane_invasion_count", 0)

        # Time of day
        sim_seconds = getattr(snapshot.timestamp, "elapsed_seconds", 0.0) % 86400
        time_of_day = "day" if sim_seconds < 43200 else "night"

        # Off-lane and collision flags
        off_lane = getattr(ego, "off_lane", False)
        collision_detected = getattr(ego, "collision_detected", False)

        # Context update
        context.update({
            "system_speed": round(speed_kmh, 2),
            "yaw_rate": yaw_rate,
            "roll_rate": roll_rate,
            "pitch_rate": pitch_rate,
            "steering_angle": steering_angle,
            "steering_rate": steering_rate,
            "lateral_acceleration": lateral_acc,
            "longitudinal_acceleration": longitudinal_acc,
            "roll_angle": roll_angle,
            "pitch_angle": pitch_angle,
            "yaw_angle": yaw_angle,
            "sideslip_angle": sideslip_angle,
            "heading_error": heading_error,
            "rollover_risk_index": rollover_risk_index,
            "wheel_lift_detected": wheel_lift_detected,
            "max_roll_angle_observed": ego.max_roll_angle,
            "num_rollover_left": ego.num_rollover_left,
            "num_rollover_right": ego.num_rollover_right,
            "lane_invasion_count": lane_invasion_count,
            "min_obstacle_distance": min_obstacle_distance,
            "time_to_collision": time_to_collision,
            "time_of_day": time_of_day,
            "off_lane": off_lane,
            "collision_detected": collision_detected
        })

        return context


    def start_listener(self):
        if self._listener_thread and self._listener_thread.is_alive():
            print("[WARN] Listener already running.")
            return
        self._stop_event.clear()
        self._listener_thread = threading.Thread(target=self._listen_loop, daemon=True)
        self._listener_thread.start()
        print("[INFO] Risk Monitor listener started.")

    def stop_listener(self):
        self._stop_event.set()
        if self._sock:
            try:
                self._sock.close()
            except Exception:
                pass
        if self._listener_thread:
            self._listener_thread.join(timeout=3)
        print("[INFO] Listener stopped.")

    def _listen_loop(self):
        last_log_time = 0.0
        LOG_PERIOD = self.log_period
        try:
            self._sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            self._sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self._sock.bind(("0.0.0.0", self.listen_port))
            self._sock.settimeout(0.05)
        except OSError as e:
            print(f"[ERROR] Cannot bind UDP {self.listen_port}: {e}")
            return

        print("[INFO] Listening for context and attack events...")

        try:
            while not self._stop_event.is_set():
                now = time.time()
                if self.ego_vehicle:
                    if now - last_log_time >= LOG_PERIOD:
                        self.log_context_parameters(now)
                        last_log_time = now
                try:
                    data, _ = self._sock.recvfrom(4096)
                    msg = json.loads(data.decode())
                    if "context" in msg and isinstance(msg["context"], dict):
                        self.context.update(msg["context"])
                    event = msg.get("event")
                    if event == "attack_started":
                        self.attack_name = msg.get("attack_name", "unknown")
                        self.notify_attack_start()
                    elif event == "attack_stopped":
                        self.notify_attack_stop(msg.get("attack_name", "unknown"))
                except socket.timeout:
                    pass
                except json.JSONDecodeError:
                    print("[WARN] Invalid JSON received.")
                except Exception as e:
                    print(f"[WARN] Listener error: {e}")
        finally:
            self._sock.close()
            print("[INFO] Listener stopped.")


    def notify_attack_start(self):
        self.active_attack = self.attack_name
        self.selected_scenarios_current_attack.clear()
        # New incident: runtime impact factors restart from the design-time
        # baseline B_k(d_j, 0), so clear any carried-over recursive state.
        self.impact_state = {}

        print(f"\n[ALERT] Attack detected: {self.attack_name}")
        self.context["sensor_layer"] = self.map_attack_to_layer(self.attack_name)
        self.system_impact = 0.0
        self.system_risk = 2.5


        if not self.mitigation_manager:
            state_file = os.path.join("results", "scenario_state.json")
            host, port = "127.0.0.1", 2000
            try:
                self.world, self.ego_vehicle, self.sensors = setup_world_and_vehicle(state_file, host, port, self.wait_for_ego)
                self.mitigation_manager = MitigationManager(world=self.world, vehicle=self.ego_vehicle)
            except Exception as e:
                print(f"[WARN] Could not initialize CARLA context: {e}")
                self.world, self.ego_vehicle, self.sensors = None, None, []
                self.mitigation_manager = MitigationManager(world=None, vehicle=None)

        try:
            risk_threshold=2.5
            iteration = 1

            if self.system_risk < risk_threshold: 
                if iteration == 1:
                    print("[INFO]: The current risk is below the threshold.")
                    print(
                        "Driver Notification: The risk of this attack is currently very low, "
                        "but please schedule a maintenance check or review later."
                    )
            else:
                self.evaluate_risk_and_mitigate()
                while self.system_risk >= risk_threshold:
                    print(f"[Iteration]: {iteration}")
                    self.evaluate_risk_and_mitigate()
                    iteration += 1
        except Exception as e:
            print(f"[ERROR] Exception in evaluate_risk_and_mitigate: {e}")

    def notify_attack_stop(self, attack_name):
        print(f"[INFO] Mitigation confirmed: attack '{attack_name}' successfully stopped.")
        if hasattr(self, "attack_name") and self.attack_name == attack_name:
            self.attack_name = None

    def map_attack_to_layer(self, attack_type):
        attack_type = attack_type.lower()
        if "camera" in attack_type:
            return "camera"
        elif "gps" in attack_type:
            return "gps"
        elif "steer" in attack_type:
            return "steering"
        elif "throttle" in attack_type or "brake" in attack_type:
            return "braking"
        elif "sensor" in attack_type:
            return "perception"
        else:
            return "unknown"

    def evaluate_risk_and_mitigate(self, risk_threshold=1.5):

        # 1. Select relevant damage scenarios
        relevant_ds = self.select_relevant_damage_scenarios()

        if not relevant_ds:
            print("[INFO] No relevant damage scenarios found for current context.")
            return

        # 2. Update impact scores and select critical scenario
        critical_ds = self.select_critical_scenario(relevant_ds)

        if not critical_ds:
            print("[WARN] No critical scenario identified.")
            return

        print(
            f"[INFO] Critical scenario selected: {critical_ds['id']}, {critical_ds['name']} "
            f"(total impact={critical_ds['total_impact']:.3f})"
        )

        # 3. Compute initial risk
        self.system_risk = self.calculate_risk()
        print(
            f"[RISK] Before mitigation: {self.system_risk:.3f} "
            f"({self.classify_risk(self.system_risk)})"
        )

        # 4. Stop loop if risk below threshold
        if self.system_risk <= risk_threshold:
            print(
                f"[INFO] Risk below threshold ({risk_threshold}). "
                f"Monitoring for new attacks."
            )
            return
        
        # 5. Select best mitigation
        mitigation_delay = 1.5
        time.sleep(mitigation_delay)
        mitigation = self.select_best_mitigation(critical_ds, self.context)

        if mitigation:
            print(f"[MITIGATION] Applying: {mitigation['name']}")
            self.apply_mitigation(mitigation)

            # 6. Recompute risk after mitigation
            self.system_risk = self.calculate_risk()
            print(
                f"[RISK] After mitigation: {self.system_risk:.3f} "
                f"({self.classify_risk(self.system_risk)})"
            )
        else:
            print("[WARN] No applicable mitigation found.")


    def calculate_risk(self):
  
        MAX_FEASIBILITY = 3.9
        MAX_IMPACT = 1.0
        RISK_SCALE_FACTOR = 10.0 / (MAX_FEASIBILITY * MAX_IMPACT)

        raw_risk = float(self.system_feasibility) * float(self.system_impact)
        scaled_risk = raw_risk * RISK_SCALE_FACTOR
        return max(0.0, min(scaled_risk, 10.0))

    def classify_risk(self, risk_score):
        if 0 <= risk_score < 2.5:
            return "Low"
        elif 2.5 <= risk_score < 5.0:
            return "Medium"
        elif 5.0 <= risk_score < 7.5:
            return "High"
        elif 7.5 <= risk_score <= 10:
            return "Critical"
        else:
            return "Unknown"

    def classify_impact(self, total_impact):
        if 0.235 <= total_impact <= 0.26:
            return "Negligible"
        elif 0.27 <= total_impact < 0.384:
            return "Minor"
        elif 0.384 <= total_impact < 0.584:
            return "Major"
        elif 0.584 <= total_impact < 0.7:
            return "Critical"
        elif 0.7 <= total_impact <= 1.0:
            return "Catastrophic"
        else:
            return "Unknown Impact"
    

    def match_categorical_multi(self, current_val, scenario_val):
        if current_val is None or scenario_val is None:
            return 0, None

        if isinstance(scenario_val, (list, tuple, set)):
            return (4, None) if current_val in scenario_val else (0, None)

        # Fallback to original logic
        if isinstance(scenario_val, str):
            if scenario_val == "any":
                return 1, None
            return (4, None) if current_val == scenario_val else (0, None)

        return 0, None

    def select_relevant_damage_scenarios(self, top_n=3, debug=True):

        def match_value(current_val, scenario_val):
            if current_val is None or scenario_val is None:
                return 0, None

            if isinstance(scenario_val, str):
                if scenario_val == "any":
                    return 1, None
                return (3, None) if current_val == scenario_val else (0, None)

            if isinstance(scenario_val, bool):
                return (3, None) if bool(current_val) == scenario_val else (0, None)

            if isinstance(scenario_val, (list, tuple)) and len(scenario_val) == 2:
                try:
                    cur = float(current_val)
                    low = float(scenario_val[0])
                    high = float(scenario_val[1])
                except (TypeError, ValueError):
                    return 0, None

                if low <= cur <= high:
                    width = max(high - low, 1e-6)
                    return 1, width
                return 0, None

            if isinstance(scenario_val, (int, float)):
                return (3, None) if current_val == scenario_val else (0, None)

            return 0, None

        INTERVAL_SCORING_RULES = {
            "system_speed": "longer_better",
            "yaw_rate": "shorter_better",
            "steering_angle": "shorter_better",
            "steering_rate": "shorter_better",
            "lateral_deviation": "longer_better",
            "min_obstacle_distance": "shorter_better",
            "time_to_collision": "shorter_better",
            "lane_invasion_count": "longer_better",
            "longitudinal_acceleration": "longer_better",
            "cloudiness": "longer_better",
            "precipitation": "longer_better",
            "fog_density": "longer_better",
            "sun_altitude_angle": "shorter_better",
            "temperature": "shorter_better",
            "precipitation_deposits": "longer_better",
            "roll_angle": "longer_better",
            "pitch_angle": "longer_better",
            "roll_rate": "shorter_better",
            "pitch_rate": "shorter_better",
            "heading_error": "longer_better",
            "max_roll_angle_observed": "longer_better",
            "center_of_mass": "shorter_better"
        }

        def ranked_interval_score(current_val, field_path, ds_id):
            matching_intervals = []

            for ds_other in self.damage_scenarios.values():
                val = ds_other.get("context_profile", {})
                for f in field_path:
                    if val is None:
                        break
                    val = val.get(f, None)

                m_val, width = match_value(current_val, val)
                if m_val > 0 and width is not None:
                    matching_intervals.append((ds_other["id"], width))

            if not matching_intervals:
                return 0

            param_name = field_path[-1]
            score_type = INTERVAL_SCORING_RULES.get(param_name, "shorter_better")

            if score_type == "shorter_better":
                matching_intervals.sort(key=lambda x: x[1])
            else:
                matching_intervals.sort(key=lambda x: -x[1])

            num_matches = len(matching_intervals)
            rank_score = {
                ds_id_: num_matches - rank
                for rank, (ds_id_, _) in enumerate(matching_intervals)
            }
            return rank_score.get(ds_id, 0)

        def relevance_score(ds):
            score = 0.0
            ctx = ds.get("context_profile", {})
            current = self.context

            if ds["id"] in self.selected_scenarios_current_attack:
                return -1

            debug_rows = []

            def record(field, scenario_val, current_val, contribution):
                debug_rows.append({
                    "Parameter": field,
                    "Scenario Value": scenario_val,
                    "Current Context": current_val,
                    "Score": contribution
                })

            # Top-level fields
            top_level_fields = [
                "sensor_layer", "active_attack_type", "attack_target_layer",
                "attack_duration", "weather_type", "road_condition",
                "time_of_day", "location_type", "traffic_density",
                "vehicle_mode", "ecu_health", "ecu_firmware_integrity"
            ]
            PRIORITY_MULTI_FIELDS = {
                "sensor_layer",
                "active_attack_type",
                "attack_target_layer"
            }
            for field in top_level_fields:
                if field in ctx:
                    if field in PRIORITY_MULTI_FIELDS:
                        m, _ = self.match_categorical_multi(current.get(field), ctx.get(field))
                    else:
                        m, _ = match_value(current.get(field), ctx.get(field))

                    score += m
                    record(field, ctx.get(field), current.get(field), m)


            # Numeric fields
            numeric_fields = [
                "system_speed", "yaw_rate", "steering_angle", "steering_rate",
                "lateral_deviation", "min_obstacle_distance",
                "time_to_collision", "lane_invasion_count",
                "longitudinal_acceleration"
            ]
            for field in numeric_fields:
                if field in ctx:
                    fs = ranked_interval_score(current.get(field), [field], ds["id"])
                    score += fs
                    record(field, ctx.get(field), current.get(field), fs)

            # Boolean fields
            for field in ["off_lane", "collision_detected"]:
                if field in ctx:
                    m, _ = match_value(current.get(field), ctx.get(field))
                    score += m
                    record(field, ctx.get(field), current.get(field), m)

            # Weather params
            for field, val in ctx.get("weather_params", {}).items():
                cur = current.get("weather_params", {}).get(field)
                fs = ranked_interval_score(cur, ["weather_params", field], ds["id"])
                score += fs
                record(f"weather.{field}", val, cur, fs)

            # Safety-critical dynamics
            for field, val in ctx.get("safety_critical_dynamics", {}).items():
                cur = current.get("safety_critical_dynamics", {}).get(field)
                fs = ranked_interval_score(cur, ["safety_critical_dynamics", field], ds["id"])
                score += fs
                record(f"safety.{field}", val, cur, fs)


            return score

        scored = []
        for ds in self.damage_scenarios.values():
            s = relevance_score(ds)
            if s >= 0:
                ds["relevance_score"] = s
                scored.append((ds, s))

        scored.sort(key=lambda x: x[1], reverse=True)
        top_scenarios = [ds for ds, _ in scored[:top_n]]


        return top_scenarios

   
    IMPACT_CONTEXT_PROFILE = {
        "passenger_safety": [
            "time_to_collision", "collision_detected", "off_lane",
            "lane_invasion_count", "system_speed", "yaw_rate",
            "lateral_deviation", "min_obstacle_distance",
            "rollover_risk_index", "weather_type", "road_condition"
        ],
        "operational_limitation": [
            "vehicle_mode", "system_speed", "steering_rate", "yaw_rate",
            "ecu_health", "ecu_firmware_integrity", "weather_type", "road_condition"
        ],
        "financial_loss": [
            "collision_detected", "off_lane", "rollover_risk_index",
            "system_speed", "traffic_density", "location_type", "ecu_health"
        ],
        "privacy": [
            "sensor_layer", "attack_target_layer", "active_attack_type",
            "vehicle_mode", "attack_duration"
        ]
    }

    def _get_context_value(self, param):
        current = self.context
        if param in current:
            return current[param]
        if param in current.get("weather_params", {}):
            return current["weather_params"][param]
        if param in current.get("safety_critical_dynamics", {}):
            return current["safety_critical_dynamics"][param]
        return None

    def _normalize_param(self, param, value):
        """Normalize a runtime context parameter into c_i_bar(t) in [0, 1]."""
        if value is None:
            return 0.0
        if isinstance(value, bool):
            return 1.0 if value else 0.0

        categorical = {
            "traffic_density": {"low": 0.3, "medium": 0.6, "high": 1.0},
            "weather_type": {"sunny": 0.2, "overcast": 0.4, "foggy": 0.8, "rainy": 1.0},
            "road_condition": {"dry": 0.2, "wet": 0.6, "icy": 1.0},
            "vehicle_mode": {"autonomous": 0.2, "fallback": 0.7, "manual": 0.4},
            "location_type": {"rural": 0.3, "urban": 0.6, "highway": 0.9},
            "sensor_layer": {"camera": 0.4, "lidar": 0.5, "radar": 0.6, "gps": 0.9},
            "attack_target_layer": {"sensor": 0.6, "control": 0.9, "comm": 1.0}
        }

        if param in categorical:
            return categorical[param].get(value, 0.5)

        if isinstance(value, str):
            # Unknown categorical string (e.g. active_attack_type, unmapped
            # sensor_layer values): treat "unknown"/"none"/absence as neutral,
            # any concrete named value as fully adverse for that parameter.
            return 0.0 if value in ("unknown", "none", "any") else 1.0

        try:
            v = float(value)
        except (TypeError, ValueError):
            return 0.0

        ranges = {
            "system_speed": (0, 130),
            "yaw_rate": (0, 2.0),
            "steering_rate": (0, 1.0),
            "lateral_deviation": (0, 3.5),
            "min_obstacle_distance": (0, 50),
            "time_to_collision": (0, 10),
            "attack_duration": (0, 30),
            "rollover_risk_index": (0, 1),
            "ecu_health": (0, 1),
            "ecu_firmware_integrity": (0, 1),
            "lane_invasion_count": (0, 10)
        }

        if param in ranges:
            lo, hi = ranges[param]
            normalized = (v - lo) / (hi - lo)
            # min_obstacle_distance and time_to_collision are "closer/sooner
            # is worse" -> invert so that higher normalized value = more adverse
            if param in ("min_obstacle_distance", "time_to_collision", "ecu_health", "ecu_firmware_integrity"):
                normalized = 1.0 - normalized
            return max(0.0, min(1.0, normalized))

        return max(0.0, min(1.0, v))

    def _severity_score(self, factor_key):
        params = self.IMPACT_CONTEXT_PROFILE.get(factor_key, [])
        if not params:
            return 0.0

        values = [self._normalize_param(p, self._get_context_value(p)) for p in params]
        return sum(values) / len(values)

    def select_critical_scenario(self, relevant_scenarios, debug=True):

        if not relevant_scenarios:
            return None

        # Relevance scaling is kept only for bookkeeping/inspection; scenario
        # selection itself follows the paper and depends solely on I_j(t).
        raw_rel = [ds.get("relevance_score", 0.0) for ds in relevant_scenarios]
        min_r, max_r = min(raw_rel), max(raw_rel)
        for ds in relevant_scenarios:
            r = ds.get("relevance_score", 0.0)
            ds["scaled_relevance"] = (
                0.5 if max_r == min_r else (r - min_r) / (max_r - min_r)
            )

        debug_rows = []
        best_impact = -1.0
        selected = None

        for ds in relevant_scenarios:
            ds_id = ds["id"]
            impact_factors = ds.get("impact_factors", {})
            updated_factors = {}
            factor_state = self.impact_state.setdefault(ds_id, {})

            for k, B_k_design in impact_factors.items():
                B_k_design = 0.0 if B_k_design is None else float(B_k_design)

                bounds = self.impact_bounds.get(k, {})
                B_max_k = max(bounds.values(), default=1.0)
                B_min_k = min(bounds.values(), default=0.0)

                S_k_t = self._severity_score(k)
                prev = factor_state.get(k)

                if prev is None:
                    # First observation: initialize at the design-time
                    # baseline, B_k(d_j, 0) = B_k(d_j); S_k(0) := S_k(t).
                    B_k_t = max(B_min_k, min(B_max_k, B_k_design))
                else:
                    B_k_prev, S_k_prev = prev
                    B_k_t = B_k_prev + (S_k_t - S_k_prev) * (B_max_k - B_min_k)
                    B_k_t = max(B_min_k, min(B_max_k, B_k_t))

                factor_state[k] = (B_k_t, S_k_t)
                updated_factors[k] = B_k_t

                if debug:
                    debug_rows.append({
                        "Scenario": ds_id,
                        "Impact Factor": k,
                        "B_design": round(B_k_design, 4),
                        "S_k(t)": round(S_k_t, 4),
                        "B_runtime(t)": round(B_k_t, 4)
                    })

            I_j_t = sum(updated_factors.values())  # I_j(t), Eq. 7

            ds["updated_impact_factors"] = updated_factors
            ds["total_impact"] = I_j_t

            if I_j_t > best_impact:
                best_impact = I_j_t
                selected = ds

        if debug and debug_rows:
            try:
                print(pd.DataFrame(debug_rows).to_string(index=False))
            except Exception:
                pass

        if selected:
            self.system_impact = selected["total_impact"]  # I(t) = I_D_hat(t), Eq. 9
            selected["impact_class"] = self.classify_impact(self.system_impact)
            self.selected_scenarios_current_attack.add(selected["id"])

        return selected

    def select_best_mitigation(self, ds, runtime_context):
        candidates = [
            m for m in self.mitigations.values()
            if m.get("id") in ds.get("linked_mitigations", [])
        ]
        if not candidates:
            print("No mitigation candidates linked to this scenario.\n")
            return None

        best_score = float("-inf")
        best_mitigation = None

        for m in candidates:
            sim = self.compute_context_similarity(runtime_context, m.get("contextual_parameters", {}))
            metrics = m.get("operational_metrics", {})
            benefit = metrics.get("benefit", 0.0)
            impact_reduction = metrics.get("impact_reduction", 0.0)
            cost = metrics.get("cost", 1.0)
            if cost == 0:
                cost = 1e-6

            combined_effectiveness = (benefit + 0.5 * impact_reduction) * sim
            score = combined_effectiveness / cost

            if score > best_score:
                best_score = score
                best_mitigation = m

        if not best_mitigation:
            print("No suitable mitigation found.")
            return None

        metrics = best_mitigation.get("operational_metrics", {})
        base_reduction = metrics.get("impact_reduction", 0.0)
        context = best_mitigation.get("contextual_parameters", {})

        impact_factors = ds.get("updated_impact_factors", ds.get("impact_factors", {}))
        updated_factors = {}

        def compute_sensitivity(factor, ctx, mitigation_ctx):
            sens = 1.0

            weather = ctx.get("weather_params", {})
            dynamics = ctx.get("safety_critical_dynamics", {})

            # Passenger safety
            if factor == "passenger_safety":
                fog = weather.get("fog_density", 0)
                precip = weather.get("precipitation", 0)
                rollover = dynamics.get("rollover_risk_index", 0)
                off_lane = dynamics.get("off_lane", False)
                sens = 1.0 - 0.5 * ((fog + precip) / 100) - 0.3 * rollover
                if off_lane: sens *= 0.8

            # Operational limitation
            elif factor == "operational_limitation":
                traffic = ctx.get("traffic_density", "medium")
                road = ctx.get("road_condition", "dry")
                mode = ctx.get("vehicle_mode", "autonomous")
                traffic_map = {"low": 0.1, "medium": 0.3, "high": 0.6}
                road_map = {"dry": 0.0, "wet": 0.2, "icy": 0.4}
                mode_map = {"autonomous": 0.0, "manual": 0.1, "fallback": 0.2}
                sens -= 0.3 * (traffic_map.get(traffic, 0.3) + road_map.get(road, 0.0) + mode_map.get(mode, 0.0))
                sens = max(0.0, sens)

            # Financial loss
            elif factor == "financial_loss":
                speed = dynamics.get("system_speed", 50)
                loc = ctx.get("location_type", "urban")
                traffic = ctx.get("traffic_density", "medium")
                loc_map = {"urban": 0.1, "highway": 0.3, "rural": 0.2}
                traffic_map = {"low": 0.1, "medium": 0.3, "high": 0.5}
                sens -= 0.2 * (speed / 120 + loc_map.get(loc, 0.1) + traffic_map.get(traffic, 0.3))
                sens = max(0.0, sens)

            # Privacy
            elif factor == "privacy":
                sensor = ctx.get("sensor_layer")
                target = ctx.get("attack_target_layer")
                attack_dur = ctx.get("attack_duration", 0.0)
                sens -= 0.3 * ((0.5 if sensor else 0.0) + (0.5 if target else 0.0) + 0.2 * (attack_dur / 30))
                sens = max(0.0, sens)

            if factor == "operational_limitation" and "system_speed_min" in mitigation_ctx and "system_speed_max" in mitigation_ctx:
                min_s = mitigation_ctx.get("system_speed_min", 0)
                max_s = mitigation_ctx.get("system_speed_max", 120)
                cur_s = dynamics.get("system_speed", 0)
                norm = (cur_s - min_s) / max(max_s - min_s, 1e-6)
                norm = max(0.0, min(1.0, norm))
                sens *= 1.0 - 0.5 * norm  

            return max(0.0, min(1.0, sens))

        for factor, value in impact_factors.items():
            value = 0.0 if value is None else value
            sensitivity = compute_sensitivity(factor, runtime_context, context)
            effective_reduction = base_reduction * sensitivity

            bounds = self.impact_bounds.get(factor, {})
            max_bound = max(bounds.values(), default=1.0)
            min_bound = min(bounds.values(), default=0.0)

            updated_value = max(min_bound, min(max_bound, value * (1 - effective_reduction)))
            updated_factors[factor] = updated_value

        ds["updated_impact_factors"] = updated_factors
        ds["total_impact"] = max(0.0, min(sum(updated_factors.values()), 1.0))
        self.system_impact = ds["total_impact"]
        self.damage_scenarios[ds["id"]] = ds

        return best_mitigation



    def compute_context_similarity(self, runtime_context, context_profile):

        score = 0.0
        total = 0

        weather_params = context_profile.get("weather_params", {})
        for param, value_range in weather_params.items():
            runtime_value = runtime_context.get("weather_params", {}).get(param)
            if runtime_value is None:
                continue
            if isinstance(value_range, list) and len(value_range) == 2:
                min_val, max_val = value_range
                if min_val <= runtime_value <= max_val:
                    score += 1.0
                else:
                    diff = min(abs(runtime_value - min_val), abs(runtime_value - max_val))
                    range_span = max_val - min_val + 1e-6
                    score += max(0.0, 1.0 - diff / range_span)
            else:
                score += 1.0 if runtime_value == value_range else 0.0
            total += 1


        for field in ["weather_type", "road_condition", "traffic_density", "location_type", "sensor_layer"]:
            profile_val = context_profile.get(field)
            runtime_val = runtime_context.get(field)
            if profile_val and runtime_val:
                if "_or_" in profile_val:
                    options = profile_val.split("_or_")
                    score += 1.0 if runtime_val in options else 0.0
                else:
                    score += 1.0 if runtime_val == profile_val else 0.0
                total += 1

        min_speed, max_speed = context_profile.get("system_speed_min", 0), context_profile.get("system_speed_max", 200)
        current_speed = runtime_context.get("system_speed", 0)
        if min_speed <= current_speed <= max_speed:
            score += 1.0
        else:
            diff = min(abs(current_speed - min_speed), abs(current_speed - max_speed))
            score += max(0.0, 1.0 - diff / (max_speed - min_speed + 1e-6))
        total += 1

        return score / total if total > 0 else 0.0


    def apply_mitigation(self, mitigation):

        if not self.mitigation_manager:
            print("[ERROR] MitigationManager not initialized. Cannot apply mitigation.")
            return

        func = None
        for attr_name in dir(self.mitigation_manager):
            if attr_name.startswith(mitigation["id"]):
                func = getattr(self.mitigation_manager, attr_name)
                break

        if func:
            func(self.context, self.attack_name)
            print(f"[SUCCESS] Applied mitigation: {mitigation['name']}")
        else:
            print(f"[WARN] No matching function found for mitigation ID: {mitigation['id']}")

        latency = mitigation.get("operational_metrics", {}).get("latency", "medium")
        latency_map = {"low": 0.3, "medium": 0.7, "high": 1.5}
        time.sleep(latency_map.get(latency, 0.5))

    def wait_for_state_file(self):
        if not self.state_file:
            raise RuntimeError("State file path not provided to RiskMonitor")

        print(f"[INFO] Risk Monitor waiting for scenario state file: {self.state_file}")

        while not os.path.exists(self.state_file):
            print(".", end="", flush=True)
            time.sleep(1)

        print("\n[OK] Scenario state file detected.")
    
    def load_state_file(self):
        with open(self.state_file, "r") as f:
            self.scenario_state = json.load(f)

        print("[INFO] Scenario state loaded.")

import argparse

def main():
    print("         Starting Risk Monitoring Unit")

    parser = argparse.ArgumentParser(description="Risk Monitor")
    parser.add_argument(
        "--state",
        required=True,
        help="Path to scenario_state.json generated by scenario runner"
    )
    args = parser.parse_args()

    rm = RiskMonitor(state_file=args.state)
    rm.start_listener()

    def signal_handler(sig, frame):
        print("\n[INFO] Stopping Risk Monitor...")
        rm.stop_listener()
        sys.exit(0)

    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)

    while True:
        time.sleep(1)


if __name__ == "__main__":
    main()