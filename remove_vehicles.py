# remove_vehicles.py
import argparse
import math
import time
import carla
from contextlib import suppress

def destroy_vehicles(client, remove_only_stationary=False, speed_threshold=0.2):
    world = client.get_world()
    actors = world.get_actors().filter('vehicle.*')
    print(f"[remove] found {len(actors)} vehicle actors")
    removed = 0
    for v in actors:
        try:
            if remove_only_stationary:
                vel = v.get_velocity()
                speed = math.sqrt(vel.x**2 + vel.y**2 + vel.z**2)
                if speed > speed_threshold:
                    continue
            v.destroy()
            removed += 1
        except Exception as e:
            print("[remove] failed to destroy:", e)
    print(f"[remove] removed {removed} vehicles")

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=2000)
    ap.add_argument("--stationary", action="store_true", help="Only remove stationary vehicles")
    ap.add_argument("--threshold", type=float, default=0.2, help="speed threshold m/s for stationary")
    args = ap.parse_args()

    client = carla.Client(args.host, args.port)
    client.set_timeout(5.0)
    # short safety pause so the world is fully ready
    time.sleep(0.5)
    destroy_vehicles(client, remove_only_stationary=args.stationary, speed_threshold=args.threshold)
