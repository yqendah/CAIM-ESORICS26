# common/attacks.py
import time

def steering_override_attack():
    print("[ATTACK] Steering override initiated (simulated).")
    time.sleep(2)
    print("[ATTACK] Steering override completed.")

def throttle_injection_attack():
    print("[ATTACK] Throttle injection initiated (simulated).")
    time.sleep(2)
    print("[ATTACK] Throttle injection completed.")

def gnss_spoof_attack():
    print("[ATTACK] GNSS spoofing initiated (simulated).")
    time.sleep(2)
    print("[ATTACK] GNSS spoofing completed.")

def sensor_dos_attack():
    print("[ATTACK] Sensor DoS (camera/LiDAR blinding) initiated (simulated).")
    time.sleep(2)
    print("[ATTACK] Sensor DoS attack completed.")


AVAILABLE_ATTACKS = {
    "1": ("Steering Override", steering_override_attack),
    "2": ("Throttle Injection", throttle_injection_attack),
    "3": ("GNSS Spoofing", gnss_spoof_attack),
    "4": ("Sensor DoS / Blinding", sensor_dos_attack),
}
