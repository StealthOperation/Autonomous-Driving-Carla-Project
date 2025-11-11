"""
spawn_world.py  -- combined walker + vehicle spawner, fixed.

Usage examples:
# Walkers only (keeps retargeting forever)
py -3.12 .\spawn_world.py --walkers 40 --loop

# Vehicles only (basic autopilot)
py -3.12 .\spawn_world.py --vehicles 30

# Both
py -3.12 .\spawn_world.py --vehicles 30 --walkers 40 --loop
"""
import argparse
import random
import time
from contextlib import suppress

import carla


def safe_destroy(actors):
    for a in actors:
        with suppress(Exception):
            a.destroy()


def spawn_vehicles(client, world, n):
    """
    Spawn up to n vehicles using the map spawn points and enable autopilot.
    Uses basic vehicle.set_autopilot(True) to avoid TM API mismatches.
    """
    lib = world.get_blueprint_library()
    spawn_points = world.get_map().get_spawn_points()
    print(f"[vehicles] available spawn points: {len(spawn_points)}")
    if not spawn_points:
        raise RuntimeError("Map has no vehicle spawn points.")

    n_to_spawn = min(n, len(spawn_points))
    if n > len(spawn_points):
        print(f"[vehicles] requested {n}, but only {len(spawn_points)} spawn points; spawning {n_to_spawn}")

    vehicle_bps = [bp for bp in lib.filter("vehicle.*") if bp.id != "vehicle.buggy"]  # lightweight filter
    vehicles = []
    used_spawns = random.sample(spawn_points, n_to_spawn)
    for i, spawn in enumerate(used_spawns):
        bp = random.choice(vehicle_bps)
        # optional: set random color if attribute present
        if bp.has_attribute("color"):
            try:
                color = random.choice(bp.get_attribute("color").recommended_values)
                bp.set_attribute("color", color)
            except Exception:
                pass
        vehicle = world.try_spawn_actor(bp, spawn)
        if vehicle:
            try:
                # Basic autopilot (works without explicit Traffic Manager)
                vehicle.set_autopilot(True)
                vehicles.append(vehicle)
            except Exception:
                # fallback: still append and continue
                vehicles.append(vehicle)
    print(f"[vehicles] spawned {len(vehicles)} vehicles (autopilot on).")
    return vehicles


def spawn_walkers(world, n, speed_min=1.1, speed_max=1.6):
    lib = world.get_blueprint_library()
    walker_bps = lib.filter("walker.pedestrian.*")
    controller_bp = lib.find("controller.ai.walker")
    if not walker_bps or controller_bp is None:
        raise RuntimeError("Walker blueprints or controller not found. Is the map loaded?")

    # Gather N valid navmesh locations (oversample)
    transforms = []
    for _ in range(n * 4):
        loc = world.get_random_location_from_navigation()
        if loc:
            transforms.append(carla.Transform(loc))
        if len(transforms) >= n:
            break
    if len(transforms) < n:
        print(f"[walkers] only found {len(transforms)} valid navmesh points for {n} walkers; reducing count.")
        n = len(transforms)

    walkers = []
    controllers = []
    for i in range(n):
        bp = random.choice(walker_bps)
        if bp.has_attribute("is_invincible"):
            bp.set_attribute("is_invincible", "false")
        walker = world.try_spawn_actor(bp, transforms[i])
        if walker:
            walkers.append(walker)

    # Spawn controllers attached to walkers
    for w in walkers:
        ctrl = world.try_spawn_actor(controller_bp, carla.Transform(), attach_to=w)
        if ctrl:
            controllers.append(ctrl)

    # Initialize controllers: start -> short wait -> assign first destination & speed
    for ctrl in controllers:
        try:
            ctrl.start()
        except Exception:
            pass

    # tiny pause to let AI controllers initialise
    time.sleep(0.15)

    for ctrl in controllers:
        try:
            ctrl.set_max_speed(random.uniform(speed_min, speed_max))
            dest = world.get_random_location_from_navigation()
            if dest:
                ctrl.go_to_location(dest)
        except Exception:
            pass

    print(f"[walkers] spawned {len(walkers)} walkers with {len(controllers)} controllers.")
    return walkers, controllers


def retarget_loop(world, controllers, interval=10.0):
    """
    Continuously give controllers new destinations so they keep walking.
    This loop runs until KeyboardInterrupt.
    """
    print("[walkers] entering retarget loop; will assign new destinations every", interval, "s")
    try:
        while True:
            time.sleep(interval)
            for ctrl in controllers:
                try:
                    dest = world.get_random_location_from_navigation()
                    if dest:
                        ctrl.go_to_location(dest)
                except Exception:
                    # ignore an individual failure
                    pass
    except KeyboardInterrupt:
        print("[walkers] retarget loop interrupted by user.")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=2000)
    ap.add_argument("--vehicles", type=int, default=0)
    ap.add_argument("--walkers", type=int, default=0)
    ap.add_argument("--interval", type=float, default=12.0)
    ap.add_argument("--speed-min", type=float, default=1.1)
    ap.add_argument("--speed-max", type=float, default=1.6)
    ap.add_argument("--loop", action="store_true")
    args = ap.parse_args()

    client = carla.Client(args.host, args.port)
    client.set_timeout(10.0)
    world = client.get_world()

    vehicles = []
    walkers = []
    controllers = []

    try:
        if args.vehicles > 0:
            vehicles = spawn_vehicles(client, world, args.vehicles)

        if args.walkers > 0:
            walkers, controllers = spawn_walkers(world, args.walkers, args.speed_min, args.speed_max)
            # if user asked to continuously retarget -> run loop
            if args.loop and controllers:
                retarget_loop(world, controllers, args.interval)
            else:
                # let them wander for a short demonstration period
                print("[main] letting actors run for 30s (use --loop for continuous retargeting)...")
                time.sleep(30)

    except KeyboardInterrupt:
        print("[main] interrupted by user.")
    except Exception as e:
        print("[main] exception:", e)
    finally:
        print("[main] cleaning up actors...")
        # Stop walker controllers before destroy to be safe
        for c in controllers:
            with suppress(Exception):
                c.stop()
        safe_destroy(controllers)
        safe_destroy(walkers)
        safe_destroy(vehicles)
        print("[main] cleanup complete.")


if __name__ == "__main__":
    main()
