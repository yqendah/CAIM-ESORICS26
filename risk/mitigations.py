#!/usr/bin/env python3
"""
Mitigation Manager for CARLA attacks with support for stopping running attacks
and their associated progress bars by attack name.
"""
import time
from attacks.remote_launcher import PRINT_LOCK
import socket
import json

REMOTE_LAUNCHER_ADDR = ("127.0.0.1", 5006)

#!/usr/bin/env python3
"""
Mitigation Manager for CARLA attacks with support for stopping running attacks
and their associated progress bars by attack name.
"""
import time
from attacks.remote_launcher import PRINT_LOCK
import socket
import json

REMOTE_LAUNCHER_ADDR = ("127.0.0.1", 5006)

class MitigationManager:
    def __init__(self, world=None, vehicle=None):
        self.world = world
        self.vehicle = vehicle

    def _log(self, msg):
        with PRINT_LOCK:
            print(f"[MITIGATION] {msg}")

    def get_vehicle(self):
        if self.vehicle:
            return self.vehicle
        if self.world:
            vehicles = self.world.get_actors().filter('vehicle.*')
            if vehicles:
                self.vehicle = vehicles[0]
                return vehicles[0]
        self._log("No vehicle found for mitigation.")
        return None

    def stop_attack(self, attack_name=None):
        if attack_name is None:
            self._log("No attack name provided to stop.")
            return
        # self._log(f"Sending stop command for attack '{attack_name}'...")
        try:
            msg = json.dumps({
                "event": "attack_stopped",
                "attack_name": attack_name,
                "timestamp": time.time()
            })
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            sock.sendto(msg.encode(), REMOTE_LAUNCHER_ADDR)
            sock.close()
            # self._log(f"Stop command sent for attack '{attack_name}'.")
        except Exception as e:
            self._log(f"Failed to send stop command for '{attack_name}': {e}")

    # ---------- JSON-based Mitigation Actions ----------

    def M001_enter_safe_mode(self, context, attack_name=None):
        self._log("Entering safe mode...")
        context["safe_mode"] = True
        context["essential_controls_active"] = True
        context["non_critical_systems_disabled"] = True
        context.setdefault("ecu_actions", []).extend(["reinitialize_modules", "restart_ecu"])
        self.stop_attack(attack_name)
        self._log("Safe mode engaged, essential functions maintained.")

    def M002_redundant_sensor_fusion(self, context, attack_name=None):
        self._log("Activating redundant sensor fusion...")
        context.setdefault("sensor_status", {})["lidar_active"] = True
        context["sensor_status"]["radar_active"] = True
        context.setdefault("recovery_actions", []).extend(["sensor_calibration", "data_consistency_check"])
        self.stop_attack(attack_name)
        self._log("Redundant perception sources active.")

    def M003_ecu_restart(self, context, attack_name=None):
        self._log("Performing controlled ECU restart...")
        context.setdefault("ecu_status", {})["restarted"] = True
        context.setdefault("recovery_actions", []).extend(["system_integrity_check", "restore_backup_config"])
        self.stop_attack(attack_name)
        self._log("ECU restart complete, standby unit active if available.")

    def M004_network_isolation_and_rerouting(self, context, attack_name=None):
        self._log("Isolating compromised network segment...")
        context["network_isolated"] = True
        context.setdefault("recovery_actions", []).extend(["restore_communication_path", "enable_backup_route"])
        self.stop_attack(attack_name)
        self._log("Network rerouted, minimal functionality maintained.")

    def M005_notify_driver_a_security_update_is_required(self, context, attack_name=None):
        self._log("Notifying driver of security update requirement...")
        context["driver_notified"] = True
        context.setdefault("recovery_actions", []).extend(["block_command_source", "notify_security_monitor"])
        # self.stop_attack(attack_name)
        self._log("Driver notified, commands blocked if necessary.")

    def M006_adaptive_braking_override(self, context, attack_name=None):
        vehicle = self.get_vehicle()
        if vehicle:
            self._log("Temporarily overriding braking behavior...")
            control = vehicle.get_control()
            control.brake = 0.0
            vehicle.apply_control(control)
        context.setdefault("recovery_actions", []).append("sensor_recalibration")
        self.stop_attack(attack_name)
        self._log("Manual braking restored to prevent false deceleration.")

    def M007_system_resource_reallocation(self, context, attack_name=None):
        self._log("Reallocating CPU and memory resources dynamically...")
        context["cpu_memory_reallocated"] = True
        context.setdefault("recovery_actions", []).append("restore_normal_priority_after_stabilization")
        self.stop_attack(attack_name)
        self._log("Critical tasks prioritized, non-critical tasks delayed.")

    def M008_dynamic_function_reassignment(self, context, attack_name=None):
        self._log("Reassigning control functions to redundant ECU...")
        context.setdefault("control_ecu_status", {})["redundant_unit_active"] = True
        context.setdefault("recovery_actions", []).extend(["synchronize_state", "restore_primary_control"])
        self.stop_attack(attack_name)
        self._log("Redundant ECU active, critical functions maintained.")

    def M009_secure_boot_enforcement(self, context, attack_name=None):
        self._log("Secure-boot verification recommended. Expert action required.")
        context['secure_boot_required'] = True
        context['secure_boot_requested_at'] = time.time()
        context.setdefault('alerts', []).append({
            'id': 'M019_secure_boot_verification',
            'level': 'high',
            'message': 'Expert secure-boot verification required.',
            'timestamp': context['secure_boot_requested_at']
        })
        # self.stop_attack(attack_name)


    def M010_over_the_air_update_validation(self, context, attack_name=None):
        self._log("Validating OTA updates...")
        context["ota_update_validated"] = True
        context.setdefault("recovery_actions", []).extend(["rollback_update", "notify_security_team"])
        self.stop_attack(attack_name)
        self._log("OTA updates validated or rolled back if needed.")

    def M011_intrusion_detection_system_activation(self, context, attack_name=None):
        self._log("Activating IDS for network and ECU monitoring...")
        context["ids_active"] = True
        context.setdefault("recovery_actions", []).extend(["isolate_compromised_segment", "log_event_for_analysis"])
        self._log("IDS operational and monitoring enabled.")

    def M012_redundant_power_supply(self, context, attack_name=None):
        self._log("Switching to backup power supply for critical ECUs...")
        context["backup_power_active"] = True
        context.setdefault("recovery_actions", []).append("switch_to_primary_when_stable")
        self._log("Backup power engaged, critical ECUs maintained.")

    def M013_emergency_braking_override(self, context, attack_name=None):
        vehicle = self.get_vehicle()
        if vehicle:
            self._log("Engaging emergency braking override...")
            control = vehicle.get_control()
            control.brake = 0.0
            vehicle.apply_control(control)
        context.setdefault("recovery_actions", []).append("sensor_recalibration")
        self.stop_attack(attack_name)
        self._log("Emergency braking override applied, driver control restored.")

    def M014_firewall_enforcement(self, context, attack_name=None):
        self._log("Firmware update recommended. Expert action required.")
        context['ecu_update_required'] = True
        context['ecu_update_requested_at'] = time.time()
        context.setdefault('alerts', []).append({
            'id': 'M015_firmware_update_and_patch',
            'level': 'high',
            'message': 'Expert ECU firmware update required.',
            'timestamp': context['ecu_update_requested_at']
        })
        # self.stop_attack(attack_name)

    def M015_lane_keep_assist_override(self, context, attack_name=None):
        vehicle = self.get_vehicle()
        if vehicle:
            self._log("Overriding lane keep assist...")
            control = vehicle.get_control()
            control.steer = 0.0
            vehicle.apply_control(control)
        context.setdefault("recovery_actions", []).extend(["sensor_recalibration", "driver_notification"])
        self.stop_attack(attack_name)
        self._log("Lane keep assist overridden, driver in control.")

    def M016_temperature_based_throttle_limiting(self, context, attack_name=None):
        vehicle = self.get_vehicle()
        if vehicle:
            self._log("Limiting throttle due to high engine temperature...")
            control = vehicle.get_control()
            control.throttle = min(control.throttle, 0.5)
            vehicle.apply_control(control)
        context.setdefault("recovery_actions", []).extend(["gradual_cooling", "restore_normal_throttle"])
        self.stop_attack(attack_name)
        self._log("Throttle limited to prevent engine damage.")

    def M017_redundant_navigation_activation(self, context, attack_name=None):
        self._log("Switching to redundant navigation source...")
        context["navigation_backup_active"] = True
        context.setdefault("recovery_actions", []).extend(["switch_to_backup_source", "update_map_cache"])
        self._log("Redundant navigation active, routing maintained.")

    def M018_critical_ecu_health_monitoring(self, context, attack_name=None):
        self._log("Monitoring critical ECU health...")
        context["critical_ecu_monitored"] = True
        context.setdefault("recovery_actions", []).extend(["alert_driver", "initiate_safe_mode"])
        # Monitoring only, do not stop attack automatically
        self._log("Critical ECU health monitoring active, early alerts enabled.")

    def M019_dynamic_traffic_adaptation(self, context, attack_name=None):
        self._log("Adapting vehicle behavior to traffic and road conditions...")
        context["dynamic_traffic_adaptation_active"] = True
        context.setdefault("recovery_actions", []).extend(["notify_driver", "adjust_speed_and_distance"])
        self._log("Traffic adaptation active, vehicle behavior adjusted safely.")

    def M020_emergency_stop_activation(self, context, attack_name=None):
        vehicle = self.get_vehicle()
        if vehicle:
            self._log("Triggering emergency stop!")
            control = vehicle.get_control()
            control.throttle = 0.0
            control.brake = 1.0
            vehicle.apply_control(control)
        context.setdefault("recovery_actions", []).extend(["system_restart", "driver_notification"])
        self.stop_attack(attack_name)
        self._log("Emergency stop applied, vehicle halted to prevent collision.")




# class MitigationManager:
#     def __init__(self, world=None, vehicle=None):
#         self.world = world
#         self.vehicle = vehicle

#     def _log(self, msg):
#         with PRINT_LOCK:
#             print(f"[MITIGATION] {msg}")

#     def get_vehicle(self):
#         if self.vehicle:
#             return self.vehicle
#         if self.world:
#             vehicles = self.world.get_actors().filter('vehicle.*')
#             if vehicles:
#                 self.vehicle = vehicles[0]
#                 return vehicles[0]
#         self._log("No vehicle found for mitigation.")
#         return None

#     # ================= Helper to stop attacks =================
#     def stop_attack(self, attack_name=None):
#         """
#         Send a stop command to the remote launcher for a running attack by name.
#         """
#         if attack_name is None:
#             self._log("No attack name provided to stop.")
#             return

#         self._log(f"Sending stop command for attack '{attack_name}'...")

#         try:
#             msg = json.dumps({
#                 "event": "attack_stopped",
#                 "attack_name": attack_name,
#                 "timestamp": time.time()
#             })

#             sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
#             sock.sendto(msg.encode(), REMOTE_LAUNCHER_ADDR)
#             sock.close()

#             self._log(f"Stop command sent for attack '{attack_name}'.")
#         except Exception as e:
#             self._log(f"Failed to send stop command for '{attack_name}': {e}")

#     # ================= Mitigations =================

#     # --------- Sensor-Level (M01-M05) ---------
#     def M001_sensor_recalibration(self, context, attack_name=None):
#         self._log("Recalibrating sensors...")
#         context.setdefault("sensor_status", {})["recalibrated"] = True
#         time.sleep(1)
#         self._log("Sensors recalibrated successfully.")
#         self.stop_attack(attack_name)

#     def M002_redundant_sensor_fusion(self, context, attack_name=None):
#         self._log("Activating redundant sensor fusion...")
#         context.setdefault("sensor_status", {})["lidar_active"] = True
#         context["sensor_status"]["radar_active"] = True
#         time.sleep(0.8)
#         self._log("Redundant sensor fusion active.")
#         self.stop_attack(attack_name)

#     def M003_camera_recovery_and_reboot(self, context, attack_name=None):
#         self._log("Rebooting camera subsystem...")
#         time.sleep(1)
#         context.setdefault("sensor_status", {})["camera_online"] = True
#         self._log("Camera rebooted and feed restored.")
#         self.stop_attack(attack_name)

#     def M004_weather_compensation_mode(self, context, attack_name=None):
#         self._log("Activating weather compensation...")
#         context["weather_compensation"] = True
#         time.sleep(0.5)
#         self._log("Weather compensation mode enabled.")
#         self.stop_attack(attack_name)

#     def M005_sensor_data_validation(self, context, attack_name=None):
#         self._log("Applying sensor data validation filters...")
#         context.setdefault("sensor_status", {})["validation_filter"] = True
#         time.sleep(0.5)
#         self._log("Sensor data validation engaged.")
#         self.stop_attack(attack_name)

#     # --------- Communication / Network (M06-M10) ---------
#     def M006_network_isolation_and_rerouting(self, context, attack_name=None):
#         self._log("Isolating compromised network segment...")
#         context["network_isolation"] = True
#         time.sleep(1)
#         self._log("Network rerouted.")
#         self.stop_attack(attack_name)

#     def M007_intrusion_detection_activation(self, context, attack_name=None):
#         self._log("Activating IDS...")
#         context["ids_active"] = True
#         time.sleep(0.6)
#         self._log("IDS fully operational.")
#         self.stop_attack(attack_name)

#     def M008_secure_channel_reestablishment(self, context, attack_name=None):
#         self._log("Re-establishing secure channel...")
#         context["secure_channel_reestablished"] = True
#         time.sleep(0.8)
#         self._log("Secure channel restored.")
#         self.stop_attack(attack_name)

#     def M009_command_authorization_enforcement(self, context, attack_name=None):
#         self._log("Enforcing command authorization checks...")
#         context["command_validation"] = True
#         time.sleep(0.5)
#         self._log("Command authorization active.")
#         self.stop_attack(attack_name)

#     def M010_remote_access_block(self, context, attack_name=None):
#         self._log("Blocking remote access channels...")
#         context["remote_access_blocked"] = True
#         time.sleep(0.7)
#         self._log("Remote access blocked.")
#         self.stop_attack(attack_name)

#     # --------- ECU / Firmware (M11-M15) ---------
#     def M011_ecu_restart(self, context, attack_name=None):
#         self._log("Restarting ECU...")
#         time.sleep(1)
#         self._log("ECU restarted safely.")
#         self.stop_attack(attack_name)

#     def M012_ecu_firmware_rollback(self, context, attack_name=None):
#         self._log("Firmware rollback recommended. Expert action required.")
#         context['ecu_rollback_required'] = True
#         context['ecu_rollback_requested_at'] = time.time()
#         context.setdefault('alerts', []).append({
#             'id': 'M012_ecu_firmware_rollback',
#             'level': 'high',
#             'message': 'Expert ECU firmware rollback required.',
#             'timestamp': context['ecu_rollback_requested_at']
#         })
#         self.stop_attack(attack_name)

#     def M013_secure_boot_verification(self, context, attack_name=None):
#         self._log("Performing secure boot verification...")
#         time.sleep(1)
#         self._log("Secure boot verified.")
#         self.stop_attack(attack_name)

#     def M014_runtime_ecu_attestation(self, context, attack_name=None):
#         self._log("Performing ECU attestation...")
#         context["ecu_attested"] = True
#         time.sleep(1)
#         self._log("ECU attestation complete.")
#         self.stop_attack(attack_name)

#     def M015_firmware_update_and_patch(self, context, attack_name=None):
#         self._log("Firmware update recommended. Expert action required.")
#         context['ecu_update_required'] = True
#         context['ecu_update_requested_at'] = time.time()
#         context.setdefault('alerts', []).append({
#             'id': 'M015_firmware_update_and_patch',
#             'level': 'high',
#             'message': 'Expert ECU firmware update required.',
#             'timestamp': context['ecu_update_requested_at']
#         })
#         self.stop_attack(attack_name)

#     # --------- Control & Actuation (M16-M18) ---------
#     def M016_adaptive_braking_override(self, context, attack_name=None):
#         vehicle = self.get_vehicle()
#         if vehicle:
#             self._log("Overriding braking...")
#             control = vehicle.get_control()
#             control.brake = 0.0
#             vehicle.apply_control(control)
#             time.sleep(0.5)
#             self._log("Manual braking restored.")
#         self.stop_attack(attack_name)

#     def M017_actuator_reassignment_and_redundancy_activation(self, context, attack_name=None):
#         self._log("Activating redundant actuator control...")
#         context["actuator_redundancy_active"] = True
#         time.sleep(1)
#         self._log("Actuator reassignment successful.")
#         self.stop_attack(attack_name)

#     def M018_safe_mode_engagement(self, context, attack_name=None):
#         vehicle = self.get_vehicle()
#         self._log("Engaging safe mode...")
#         if vehicle:
#             control = vehicle.get_control()
#             control.throttle = 0.3
#             control.brake = 0.2
#             vehicle.apply_control(control)
#             self._log("Vehicle safe mode active.")
#         self.stop_attack(attack_name)

#     # --------- System-Level / Cloud (M19-M21) ---------
#     def M019_secure_boot_verification(self, context, attack_name=None):
#         self._log("Secure-boot verification recommended. Expert action required.")
#         context['secure_boot_required'] = True
#         context['secure_boot_requested_at'] = time.time()
#         context.setdefault('alerts', []).append({
#             'id': 'M019_secure_boot_verification',
#             'level': 'high',
#             'message': 'Expert secure-boot verification required.',
#             'timestamp': context['secure_boot_requested_at']
#         })
#         # self.stop_attack(attack_name)

#     def M020_can_gateway_isolation(self, context, attack_name=None):
#         self._log("Isolating CAN gateway...")
#         context["can_gateway_isolated"] = True
#         time.sleep(1)
#         self._log("CAN gateway isolated.")
#         self.stop_attack(attack_name)
