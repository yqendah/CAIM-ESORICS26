import carla

def configure_tm(client, port, ego):
    tm = client.get_trafficmanager(port)
    tm.set_synchronous_mode(True)
    tm.set_global_distance_to_leading_vehicle(2.5)
    tm.global_percentage_speed_difference(0.0)

    ego.set_autopilot(True, port)
    tm.auto_lane_change(ego, True)
    tm.distance_to_leading_vehicle(ego, 8.0)
    tm.vehicle_percentage_speed_difference(ego, 5.0)
    tm.ignore_lights_percentage(ego, 0.0)
    tm.ignore_signs_percentage(ego, 0.0)

    return tm
