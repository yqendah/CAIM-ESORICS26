import carla

def attach_standard_sensors(world, bp_lib, vehicle):
    sensors = []

    # RGB camera
    cam_bp = bp_lib.find('sensor.camera.rgb')
    cam_bp.set_attribute('image_size_x', '800')
    cam_bp.set_attribute('image_size_y', '600')
    cam_bp.set_attribute('fov', '100')
    camera = world.spawn_actor(
        cam_bp,
        carla.Transform(carla.Location(x=-6.0, z=3.0), carla.Rotation(pitch=-15)),
        attach_to=vehicle
    )
    sensors.append(camera)

    # LiDAR
    lidar_bp = bp_lib.find('sensor.lidar.ray_cast')
    lidar_bp.set_attribute('range', '50')
    lidar_bp.set_attribute('rotation_frequency', '20')
    lidar_bp.set_attribute('points_per_second', '100000')
    lidar = world.spawn_actor(
        lidar_bp,
        carla.Transform(carla.Location(x=0, z=2.5)),
        attach_to=vehicle
    )
    sensors.append(lidar)

    # Radar
    radar_bp = bp_lib.find('sensor.other.radar')
    radar_bp.set_attribute('horizontal_fov', '30')
    radar_bp.set_attribute('vertical_fov', '30')
    radar_bp.set_attribute('range', '100')
    radar = world.spawn_actor(
        radar_bp,
        carla.Transform(carla.Location(x=2.0, z=1.0)),
        attach_to=vehicle
    )
    
    def radar_callback(data):
        min_dist = 100.0
        ttc = 100.0
        for detection in data:
            # depth is distance, velocity is relative speed (negative means closing)
            if detection.depth < min_dist:
                min_dist = detection.depth
                # If velocity is negative, the object is getting closer
                if detection.velocity < -0.1: 
                    ttc = abs(detection.depth / detection.velocity)
        
        vehicle.min_obstacle_distance = round(min_dist, 2)
        vehicle.time_to_collision = round(ttc, 2)

    radar.listen(radar_callback)
    sensors.append(radar)

    # Collision
    collision_bp = bp_lib.find('sensor.other.collision')
    collision = world.spawn_actor(collision_bp, carla.Transform(), attach_to=vehicle)
    def collision_callback(event):
        vehicle.collision_detected = True
        
    collision.listen(collision_callback)
    sensors.append(collision)


    # Lane Invasion Sensor
    lane_bp = bp_lib.find('sensor.other.lane_invasion')
    lane_invasion = world.spawn_actor(lane_bp, carla.Transform(), attach_to=vehicle)
    
    def lane_callback(event):
        vehicle.lane_invasion_count += 1
        vehicle.off_lane = True
        
    lane_invasion.listen(lane_callback)
    sensors.append(lane_invasion)


    # IMU 
    imu_bp = bp_lib.find('sensor.other.imu')
    imu = world.spawn_actor(imu_bp, carla.Transform(), attach_to=vehicle)
    
    def imu_callback(data):
        # We attach the raw sensor data to the vehicle for the monitor to read
        vehicle.imu_data = {
            'gyro': data.gyroscope,          # For Yaw/Roll/Pitch rates
            'accel': data.accelerometer,     # For Lateral/Longitudinal accel
            'compass': data.compass          # For Heading
        }

    imu.listen(imu_callback)
    sensors.append(imu)
    
    # GNSS
    gnss_bp = bp_lib.find('sensor.other.gnss')
    gnss = world.spawn_actor(gnss_bp, carla.Transform(), attach_to=vehicle)
    sensors.append(gnss)

    return sensors
