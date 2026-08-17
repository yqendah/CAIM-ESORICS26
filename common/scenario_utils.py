import carla
import random
import time
import json
import os

def write_scenario_state(path, ego, sensors, tm_port=8000):
    data = {
        "timestamp": time.time(),
        "ego_id": ego.id,
        "sensor_ids": [s.id for s in sensors] if sensors else [],
        "tm_port": tm_port
    }
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        json.dump(data, f)
    print(f"[scenario] wrote state file to {path}")

def attach_lane_invasion_sensor(world, ego):
    if hasattr(ego, "lane_invasion_sensor"):
        return  # already attached

    bp_library = world.get_blueprint_library()
    lane_bp = bp_library.find("sensor.other.lane_invasion")
    lane_sensor = world.spawn_actor(lane_bp, carla.Transform(), attach_to=ego)

    # Initialize count
    ego.lane_invasion_count = 0

    # Callback increments counter
    lane_sensor.listen(lambda event: setattr(
        ego,
        "lane_invasion_count",
        getattr(ego, "lane_invasion_count", 0) + 1
    ))

    ego.lane_invasion_sensor = lane_sensor
    print(f"[INFO] Lane invasion sensor attached to ego (id={ego.id})")

def spawn_ego_vehicle(world, bp_lib, model_id):
    bp = bp_lib.filter(model_id)[0]
    spawn_point = random.choice(world.get_map().get_spawn_points())
    ego = world.try_spawn_actor(bp, spawn_point)

    if ego is None:
        raise RuntimeError("Failed to spawn ego vehicle.")
    
    ego.lane_invasion_count = 0
    ego.off_lane = False
    ego.collision_detected = False
    ego.min_obstacle_distance = 100.0
    ego.time_to_collision = 100.0
    ego.prev_steer = 0.0
    ego.imu_data = None
    ego.lane_invasion_count = 0
    ego.off_lane = False
    ego.collision_detected = False
    ego.min_obstacle_distance = 100.0
    ego.time_to_collision = 100.0
    ego.imu_data = {'gyro': carla.Vector3D(), 'accel': carla.Vector3D()}
    ego.vehicle_mode = "autonomous"
    ego.ecu_health = 1.0
    ego.ecu_firmware_integrity = 1.0

    return ego

def spawn_npcs(world, bp_lib, tm, port, count=10):
    npcs = []
    spawn_points = world.get_map().get_spawn_points()
    for _ in range(count):
        bp = random.choice(bp_lib.filter('vehicle.*'))
        sp = random.choice(spawn_points)
        npc = world.try_spawn_actor(bp, sp)
        if npc:
            npc.set_autopilot(True, port)
            tm.auto_lane_change(npc, True)
            tm.distance_to_leading_vehicle(npc, random.uniform(4.0, 10.0))
            tm.vehicle_percentage_speed_difference(npc, random.uniform(0, 30))
            npcs.append(npc)
    return npcs


# 🧍 Pedestrian Spawner
def spawn_pedestrians(world, count=20):
    bp_lib = world.get_blueprint_library()
    walkers = []
    walker_controllers = []
    spawn_points = []

    for _ in range(count):
        loc = world.get_random_location_from_navigation()
        if loc:
            spawn_points.append(carla.Transform(loc))

    # Spawn pedestrians
    for sp in spawn_points:
        walker_bp = random.choice(bp_lib.filter('walker.pedestrian.*'))
        walker_bp.set_attribute('is_invincible', 'false')
        walker = world.try_spawn_actor(walker_bp, sp)
        if walker:
            walkers.append(walker)

    # Spawn controllers for pedestrians
    walker_controller_bp = bp_lib.find('controller.ai.walker')
    for walker in walkers:
        controller = world.spawn_actor(walker_controller_bp, carla.Transform(), attach_to=walker)
        walker_controllers.append(controller)

    # Start pedestrians walking around randomly
    for controller in walker_controllers:
        controller.start()
        controller.go_to_location(world.get_random_location_from_navigation())
        controller.set_max_speed(random.uniform(1.0, 2.5))  # m/s

    print(f"Spawned {len(walkers)} pedestrians.")
    return walkers + walker_controllers


def cleanup(actors):
    for a in actors:
        try:
            a.destroy()
        except Exception:
            pass
