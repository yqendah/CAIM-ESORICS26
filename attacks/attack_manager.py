#!/usr/bin/env python3

import threading
import time
import random
import traceback
from types import SimpleNamespace

try:
    import carla
except Exception:
    carla = None


class AttackManager:
    def __init__(self, client, world, vehicle, sensors=None, logger=None):
        self.client = client
        self.world = world
        self.vehicle = vehicle
        self.ego = vehicle
        self.sensors = sensors or []
        self.logger = logger or (lambda d: None)
        self.threads = []
        self.stop_event = threading.Event()
        self._sensor_cache = {} 
        self.tm_port = getattr(self, 'tm_port', None)

    def _log(self, name, info=None):
        entry = {'time': time.time(), 'attack': name, 'info': info}
        try:
            self.logger(entry)
        except Exception:
            pass

    def stop_all(self):
        self.stop_event.set()
        for t in list(self.threads):
            try:
                if t.is_alive():
                    t.join(timeout=1.0)
            except Exception:
                pass
        self.stop_event.clear()

    def steering_override_attack(self, start_after=5.0, duration=18.0,
                                 magnitude=0.8, burst=0.5, pause=0.8, apply_hz=20):
        def run():
            self._log('steering.start', {'start_after': start_after, 'duration': duration,
                                         'magnitude': magnitude, 'burst': burst, 'pause': pause})
            t0 = time.time()
            while time.time() - t0 < float(start_after):
                if self.stop_event.is_set():
                    self._log('steering.aborted_before_start')
                    return
                time.sleep(0.05)

            if self.vehicle is None:
                self._log('steering.error', {'err': 'no_vehicle'})
                return

            had_autopilot = False
            try:
                try:
                    if getattr(self, 'tm_port', None) is not None:
                        try:
                            self.vehicle.set_autopilot(False, self.tm_port)
                            had_autopilot = True
                        except Exception:
                            self.vehicle.set_autopilot(False)
                            had_autopilot = True
                    else:
                        self.vehicle.set_autopilot(False)
                        had_autopilot = True
                except Exception:
                    had_autopilot = False
            except Exception:
                had_autopilot = False

            physics_enabled_by_attack = False
            try:
                try:
                    self.vehicle.set_simulate_physics(True)
                    physics_enabled_by_attack = True
                except Exception:
                    physics_enabled_by_attack = False
            except Exception:
                physics_enabled_by_attack = False

            end_time = time.time() + float(duration)
            sleep_interval = 1.0 / max(1.0, float(apply_hz))
            try:
                while time.time() < end_time and not self.stop_event.is_set():
                    dir_val = random.choice([-1.0, 1.0])
                    steer_val = max(min(float(magnitude) * dir_val, 1.0), -1.0)
                    burst_end = time.time() + float(burst)
                    while time.time() < burst_end and not self.stop_event.is_set():
                        try:
                            ctl = self._make_vehicle_control()
                            ctl.steer = steer_val
                            ctl.throttle = 0.2 
                            ctl.brake = 0.0
                            try:
                                self.vehicle.apply_control(ctl)
                            except Exception as e:
                                self._log('steering.error', {'err': str(e)})
                                break
                            self._log('steering.pulse', {'steer': ctl.steer, 't': time.time()})
                        except Exception as e:
                            self._log('steering.error', {'err': str(e)})
                            break
                        time.sleep(sleep_interval)
                    # pause between pulses
                    pause_dead = time.time() + float(pause)
                    while time.time() < pause_dead and not self.stop_event.is_set():
                        time.sleep(0.05)
            except Exception as e:
                traceback.print_exc()
                self._log('steering.error', {'err': str(e)})

            try:
                if had_autopilot:
                    try:
                        if getattr(self, 'tm_port', None) is not None:
                            self.vehicle.set_autopilot(True, self.tm_port)
                        else:
                            self.vehicle.set_autopilot(True)
                    except Exception:
                        self._log('steering.warn', {'warn': 'failed_restore_autopilot'})
            except Exception:
                pass
            self._log('steering.end')

        try:
            print(f"[ATTACK] Started steering_override_attack (duration={duration}s)")
        except Exception:
            pass

        th = threading.Thread(target=run, daemon=True, name="steering_override")
        th.start()
        try:
            self.threads.append(th)
        except Exception:
            pass
        return th
    
    def throttle_brake_injection_attack(self,
                                        start_after=8.0,
                                        duration=10.0,
                                        throttle_val=0.9,
                                        brake_val=1.0,
                                        pulse_interval=0.8,
                                        apply_hz=25,
                                        use_hand_brake=False):

        def run():
            self._log('throttle.start', {'start_after': start_after, 'duration': duration,
                                         'throttle_val': throttle_val, 'brake_val': brake_val,
                                         'pulse_interval': pulse_interval})
            # wait period
            t0 = time.time()
            while time.time() - t0 < float(start_after):
                if self.stop_event.is_set():
                    self._log('throttle.aborted_before_start')
                    return
                time.sleep(0.05)

            if self.vehicle is None:
                self._log('throttle.error', {'err': 'no_vehicle'})
                return

            had_autopilot = False
            try:
                if getattr(self, 'tm_port', None) is not None:
                    try:
                        self.vehicle.set_autopilot(False, self.tm_port)
                        had_autopilot = True
                    except Exception:
                        try:
                            self.vehicle.set_autopilot(False)
                            had_autopilot = True
                        except Exception:
                            had_autopilot = False
                else:
                    try:
                        self.vehicle.set_autopilot(False)
                        had_autopilot = True
                    except Exception:
                        had_autopilot = False
            except Exception:
                had_autopilot = False

            physics_enabled_by_attack = False
            try:
                self.vehicle.set_simulate_physics(True)
                physics_enabled_by_attack = True
            except Exception:
                physics_enabled_by_attack = False

            try:
                vel = self.vehicle.get_velocity()
                speed = (vel.x**2 + vel.y**2 + vel.z**2) ** 0.5
                self._log('throttle.pre_attack_speed', {'speed_m_s': speed})
            except Exception:
                pass

            end_time = time.time() + float(duration)
            sleep_interval = 1.0 / max(1.0, float(apply_hz))
            try:
                while time.time() < end_time and not self.stop_event.is_set():
                    mode = random.choice(['throttle', 'brake'])
                    pulse_end = time.time() + float(pulse_interval)
                    while time.time() < pulse_end and not self.stop_event.is_set():
                        try:
                            ctl = self._make_vehicle_control()
                            ctl.steer = 0.0
                            if mode == 'throttle':
                                ctl.throttle = float(throttle_val)
                                ctl.brake = 0.0
                                ctl.hand_brake = False
                            else:
                                ctl.throttle = 0.0
                                ctl.brake = float(brake_val)
                                ctl.hand_brake = bool(use_hand_brake)
                            try:
                                self.vehicle.apply_control(ctl)
                            except Exception as e:
                                self._log('throttle.error', {'err': str(e)})
                                break
                            self._log('throttle.sample', {'mode': mode, 'throttle': ctl.throttle, 'brake': ctl.brake, 't': time.time()})
                        except Exception as e:
                            self._log('throttle.error', {'err': str(e)})
                            break
                        time.sleep(sleep_interval)

                    try:
                        vel2 = self.vehicle.get_velocity()
                        speed2 = (vel2.x**2 + vel2.y**2 + vel2.z**2) ** 0.5
                        self._log('throttle.post_pulse_speed', {'speed_m_s': speed2})
                    except Exception:
                        pass

                    rest_end = time.time() + 0.05
                    while time.time() < rest_end and not self.stop_event.is_set():
                        time.sleep(0.01)
            except Exception as e:
                traceback.print_exc()
                self._log('throttle.error', {'err': str(e)})

            try:
                if had_autopilot:
                    try:
                        if getattr(self, 'tm_port', None) is not None:
                            self.vehicle.set_autopilot(True, self.tm_port)
                        else:
                            self.vehicle.set_autopilot(True)
                    except Exception:
                        self._log('throttle.warn', {'warn': 'failed_restore_autopilot'})
            except Exception:
                pass

            try:
                velf = self.vehicle.get_velocity()
                speedf = (velf.x**2 + velf.y**2 + velf.z**2) ** 0.5
                self._log('throttle.end', {'final_speed_m_s': speedf})
            except Exception:
                self._log('throttle.end', {'final_speed_m_s': None})

        try:
            print(f"[ATTACK] Started throttle_brake_injection_attack (duration={duration}s)")
        except Exception:
            pass

        th = threading.Thread(target=run, daemon=True, name="throttle_injection")
        th.start()
        try:
            self.threads.append(th)
        except Exception:
            pass
        return th

    def sensor_blinding_dos_attack(self, sensor_type_substr='sensor.camera', start_after=10.0, duration=8.0):
        def run():
            self._log('sensor_dos.start', {'substr': sensor_type_substr, 'start_after': start_after, 'duration': duration})
            deadline = time.time() + float(start_after)
            while time.time() < deadline:
                if self.stop_event.is_set():
                    self._log('sensor_dos.aborted_before_start')
                    return
                time.sleep(0.05)

            target = None
            for s in list(self.sensors):
                try:
                    if sensor_type_substr in s.type_id:
                        target = s
                        break
                except Exception:
                    continue

            if target is None:
                self._log('sensor_dos.none_found', {'substr': sensor_type_substr})
                return

            # cache metadata
            try:
                tid = target.type_id
                tr = target.get_transform()
                try:
                    attrs = dict(target.attributes)
                except Exception:
                    attrs = {}
                self._sensor_cache[target.id] = {'type_id': tid, 'transform': tr, 'attributes': attrs}
            except Exception as e:
                traceback.print_exc()
                self._log('sensor_dos.cache_error', {'err': str(e)})
                return

            # destroy sensor
            try:
                target.destroy()
                try:
                    self.sensors.remove(target)
                except Exception:
                    pass
                self._log('sensor_dos.destroyed', {'old_id': target.id, 'type': tid})
            except Exception as e:
                traceback.print_exc()
                self._log('sensor_dos.destroy_error', {'err': str(e)})
                return

            # keep down for duration (respect stop_event)
            down_deadline = time.time() + float(duration)
            while time.time() < down_deadline:
                if self.stop_event.is_set():
                    self._log('sensor_dos.aborted_during_down')
                    return
                time.sleep(0.05)

            # respawn using cached blueprint and attributes
            try:
                info = self._sensor_cache.get(target.id)
                if not info:
                    self._log('sensor_dos.respawn_error', {'err': 'missing_cache'})
                    return
                bp = self.world.get_blueprint_library().find(info['type_id'])
                if bp is None:
                    self._log('sensor_dos.respawn_error', {'err': f'blueprint_not_found:{info["type_id"]}'})
                    return
                # try to set attributes (best-effort)
                for k, v in info.get('attributes', {}).items():
                    try:
                        bp.set_attribute(k, v)
                    except Exception:
                        continue
                new_sensor = self.world.spawn_actor(bp, info['transform'], attach_to=self.vehicle)
                if new_sensor is None:
                    self._log('sensor_dos.respawn_error', {'err': 'spawn_failed'})
                    return
                try:
                    self.sensors.append(new_sensor)
                except Exception:
                    # don't block on failure to append
                    pass
                self._log('sensor_dos.respawned', {'new_id': new_sensor.id, 'type': new_sensor.type_id})
            except Exception as e:
                traceback.print_exc()
                self._log('sensor_dos.respawn_exception', {'err': str(e)})
                return

        # one console line, then start thread
        try:
            print(f"[ATTACK] Started sensor_blinding_dos_attack (duration={duration}s)")
        except Exception:
            pass

        th = threading.Thread(target=run, daemon=True, name="sensor_dos")
        th.start()
        try:
            self.threads.append(th)
        except Exception:
            pass
        return th

    def gps_spoof_attack(self,
                        sensor_substr='sensor.other.gnss',
                        start_after=3.0,
                        duration=12.0,
                        offset=(0.0008, -0.0006),
                        forward_callback=None,
                        replace=False):
        
        def make_spoofed_obj(orig, lat_off, lon_off):
            spoof = SimpleNamespace()
            for attr in ('latitude', 'longitude', 'altitude', 'timestamp'):
                try:
                    setattr(spoof, attr, getattr(orig, attr, None))
                except Exception:
                    setattr(spoof, attr, None)
            try:
                spoof.latitude = float(spoof.latitude) + float(lat_off)
                spoof.longitude = float(spoof.longitude) + float(lon_off)
            except Exception:
                pass
            spoof._original = orig
            return spoof

        def run():
            self._log('gps_spoof.start', {'substr': sensor_substr, 'start_after': start_after, 'duration': duration, 'offset': offset})
            # wait before start
            start_deadline = time.time() + float(start_after)
            while time.time() < start_deadline:
                if self.stop_event.is_set():
                    self._log('gps_spoof.aborted_before_start')
                    return
                time.sleep(0.05)

            # find GNSS sensors
            gnss = []
            for s in list(self.sensors):
                try:
                    if sensor_substr in s.type_id:
                        gnss.append(s)
                except Exception:
                    continue

            if not gnss:
                self._log('gps_spoof.none_found', {'substr': sensor_substr})
                return

            listeners = []
            # optionally remove existing listeners (destructive)
            if replace:
                for s in gnss:
                    try:
                        s.stop()
                        self._log('gps_spoof.replace_stop', {'sensor_id': s.id})
                    except Exception:
                        pass

            # attach spoof listeners
            for s in gnss:
                active = {'on': True}
                def make_cb(sensor_actor, lat_off, lon_off, active_flag):
                    def cb(data):
                        try:
                            if not active_flag.get('on', False):
                                return
                            spoofed = make_spoofed_obj(data, lat_off, lon_off)
                            # minimal logging of a sample
                            self._log('gps_spoof.sample', {
                                'sensor_id': sensor_actor.id,
                                'orig_lat': getattr(data, 'latitude', None),
                                'orig_lon': getattr(data, 'longitude', None),
                                'spoof_lat': getattr(spoofed, 'latitude', None),
                                'spoof_lon': getattr(spoofed, 'longitude', None),
                                't': time.time()
                            })
                            # forward to optional callback
                            if callable(forward_callback):
                                try:
                                    forward_callback(sensor_actor, spoofed)
                                except Exception:
                                    pass
                            # also call simple logger hook
                            if hasattr(self, 'logger') and callable(getattr(self, 'logger')):
                                try:
                                    self.logger({'type': 'gnss_spoof', 'sensor_id': sensor_actor.id,
                                                 'lat': getattr(spoofed, 'latitude', None),
                                                 'lon': getattr(spoofed, 'longitude', None)})
                                except Exception:
                                    pass
                        except Exception:
                            try:
                                self._log('gps_spoof.listener_exception', {'err': str(traceback.format_exc())})
                            except Exception:
                                pass
                    return cb

                cb = make_cb(s, offset[0], offset[1], active)
                try:
                    s.listen(cb)
                    listeners.append((s, cb, active))
                    self._log('gps_spoof.listener_added', {'sensor_id': s.id})
                except Exception as e:
                    self._log('gps_spoof.listen_error', {'sensor_id': getattr(s, 'id', None), 'err': str(e)})
                    continue

            # keep spoof active until duration or stop_event
            end_deadline = time.time() + float(duration)
            while time.time() < end_deadline:
                if self.stop_event.is_set():
                    break
                time.sleep(0.1)

            # deactivate listeners (they remain registered but check active flag)
            for (_, _, active_flag) in listeners:
                try:
                    active_flag['on'] = False
                except Exception:
                    pass

            self._log('gps_spoof.end', {'sensors_affected': [getattr(s, 'id', None) for s,_,_ in listeners]})

        # single console line then start thread
        try:
            print(f"[ATTACK] Started gps_spoof_attack (duration={duration}s)")
        except Exception:
            pass

        th = threading.Thread(target=run, daemon=True, name="gps_spoof")
        th.start()
        try:
            self.threads.append(th)
        except Exception:
            pass
        return th

    def _make_vehicle_control(self):
        try:
            if carla is None:
                # fallback dummy control
                class Dummy:
                    def __init__(self):
                        self.throttle = 0.0
                        self.steer = 0.0
                        self.brake = 0.0
                        self.hand_brake = False
                        self.reverse = False
                return Dummy()
            current = None
            try:
                current = self.vehicle.get_control()
            except Exception:
                current = None
            ctl = carla.VehicleControl()
            if current is not None:
                for f in ('throttle', 'steer', 'brake', 'hand_brake', 'reverse', 'manual_gear_shift'):
                    try:
                        if hasattr(current, f):
                            setattr(ctl, f, getattr(current, f))
                    except Exception:
                        pass
            return ctl
        except Exception:
            # absolute fallback
            class Dummy:
                def __init__(self):
                    self.throttle = 0.0
                    self.steer = 0.0
                    self.brake = 0.0
                    self.hand_brake = False
                    self.reverse = False
            return Dummy()
