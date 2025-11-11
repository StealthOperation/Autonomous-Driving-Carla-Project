# spawn_vehicles_tm.py
import argparse
import random
import time
import carla
from contextlib import suppress

def spawn_vehicles(client, world, n, tm_port=8000, seed=None):
    lib = world.get_blueprint_library()
    spawn_points = world.get_map().get_spawn_points()
    print(f"[spawn_vehicles] spawn points available: {len(spawn_points)}")
    if not spawn_points:
        return []

    n_to_spawn = min(n, len(spawn_points))
    bps = lib.filter('vehicle.*')
    vehicles = []

    # try to get traffic manager (guarded)
    tm = None
    try:
        tm = client.get_trafficmanager(tm_port)
        print(f"[spawn_vehicles] TrafficManager available on port {tm_port}")
        # conservative defaults (call methods only if present on this TM version)
        def tm_call_if(name, *a, **k):
            if hasattr(tm, name):
                try:
                    getattr(tm, name)(*a, **k)
                except Exception as inner_e:
                    print(f"[spawn_vehicles] TrafficManager.{name}() call failed:", inner_e)
            else:
                print(f"[spawn_vehicles] TrafficManager missing method: {name}() - skipping")

        tm_call_if('set_global_distance_to_leading_vehicle', 3.0)   # metres
        tm_call_if('set_synchronous_mode', False)
        # some TM versions expose set_global_percentage_speed_difference or global_percentage_speed_difference
        if hasattr(tm, 'set_global_percentage_speed_difference'):
            tm_call_if('set_global_percentage_speed_difference', 10.0)
        else:
            tm_call_if('global_percentage_speed_difference', 10.0)

        # reduce aggressive lane changes: older API had set_lane_change_probability,
        # newer versions may have per-vehicle controls (random_left/right_lanechange_percentage)
        if hasattr(tm, 'set_lane_change_probability'):
            tm_call_if('set_lane_change_probability', 0.1)
        else:
            # best-effort: set global random lane-change percentages if available
            tm_call_if('random_left_lanechange_percentage', 0)
            tm_call_if('random_right_lanechange_percentage', 0)

        tm_call_if('set_hybrid_physics_mode', True)  # optional: fallback physics
    except Exception as e:
        print("[spawn_vehicles] TrafficManager not available or failed config:", e)
        tm = None

    chosen_spawns = random.sample(spawn_points, n_to_spawn)
    for sp in chosen_spawns:
        bp = random.choice(bps)
        # color if available
        if bp.has_attribute('color'):
            try:
                color = random.choice(bp.get_attribute('color').recommended_values)
                bp.set_attribute('color', color)
            except Exception:
                pass
        v = world.try_spawn_actor(bp, sp)
        if v:
            vehicles.append(v)
            # Attach to TM if available: set autopilot specifying the TM port
            try:
                if tm:
                    v.set_autopilot(True, tm_port)
                    # Per-vehicle TM settings for lane change and speed
                    # Defensive: check for method presence
                    if hasattr(tm, 'auto_lane_change'):
                        try:
                            tm.auto_lane_change(v, False)
                        except Exception as e:
                            print(f"[spawn_vehicles] TM.auto_lane_change failed: {e}")
                    if hasattr(tm, 'random_left_lanechange_percentage'):
                        try:
                            tm.random_left_lanechange_percentage(v, 0)
                        except Exception as e:
                            print(f"[spawn_vehicles] TM.random_left_lanechange_percentage failed: {e}")
                    if hasattr(tm, 'random_right_lanechange_percentage'):
                        try:
                            tm.random_right_lanechange_percentage(v, 0)
                        except Exception as e:
                            print(f"[spawn_vehicles] TM.random_right_lanechange_percentage failed: {e}")
                    # Optionally, set per-vehicle speed difference if available
                    if hasattr(tm, 'vehicle_percentage_speed_difference'):
                        try:
                            tm.vehicle_percentage_speed_difference(v, 10.0)
                        except Exception as e:
                            print(f"[spawn_vehicles] TM.vehicle_percentage_speed_difference failed: {e}")
                else:
                    v.set_autopilot(True)
            except Exception:
                try:
                    v.set_autopilot(True)  # fallback
                except Exception:
                    pass

    print(f"[spawn_vehicles] spawned {len(vehicles)} vehicles")
    return vehicles

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=2000)
    ap.add_argument("--count", type=int, default=20)
    ap.add_argument("--tm-port", type=int, default=8000)
    ap.add_argument("--seed", type=int, default=None)
    args = ap.parse_args()

    client = carla.Client(args.host, args.port)
    client.set_timeout(10.0)
    world = client.get_world()
    vehicles = spawn_vehicles(client, world, args.count, tm_port=args.tm_port, seed=args.seed)
    print("[spawn_vehicles] done. Spawned vehicles:", [v.id for v in vehicles])