# spawn_walkers_working.py
"""
Reliable walker spawner that handles synchronous vs async worlds,
optionally clears vehicles first, and continuously retargets walkers
so they actually walk.

Usage:
py -3.12 .\spawn_walkers_working.py --count 40 --interval 3.0 --clear-vehicles
"""

import argparse
import random
import time
import math
from contextlib import suppress

import carla


def destroy_vehicles_if_requested(world, clear_flag):
    if not clear_flag:
        return
    vehs = world.get_actors().filter("vehicle.*")
    print(f"[clear] found {len(vehs)} vehicles -> destroying them")
    for v in vehs:
        with suppress(Exception):
            v.destroy()
    print("[clear] vehicles removed")


def spawn_walkers(world, count, speed_min, speed_max, oversample_factor=6):
    lib = world.get_blueprint_library()
    walker_bps = lib.filter("walker.pedestrian.*")
    controller_bp = lib.find("controller.ai.walker")
    if not walker_bps or controller_bp is None:
        raise RuntimeError("Missing walker blueprints or controller.ai.walker")

    # collect navmesh transforms (oversample to improve chance)
    transforms = []
    attempts = count * oversample_factor
    for _ in range(attempts):
        loc = world.get_random_location_from_navigation()
        if loc:
            transforms.append(carla.Transform(loc))
        if len(transforms) >= count:
            break

    if len(transforms) < count:
        print(f"[spawn] only found {len(transforms)}/{count} navmesh points -> reducing spawn count")
        count = len(transforms)

    walkers = []
    controllers = []

    # spawn walker actors
    for i in range(count):
        bp = random.choice(walker_bps)
        if bp.has_attribute("is_invincible"):
            bp.set_attribute("is_invincible", "false")
        walker = world.try_spawn_actor(bp, transforms[i])
        if walker:
            walkers.append(walker)

    # spawn controllers (attached)
    for w in walkers:
        ctrl = world.try_spawn_actor(controller_bp, carla.Transform(), attach_to=w)
        if ctrl:
            controllers.append(ctrl)

    print(f"[spawn] spawned {len(walkers)} walkers and {len(controllers)} controllers")
    return walkers, controllers


def initialize_and_assign(world, controllers, speed_min, speed_max):
    # Start controllers, wait a small amount, then assign first destinations & speeds
    for c in controllers:
        with suppress(Exception):
            c.start()

    # Give controllers more time to initialize (helps on slower machines)
    time.sleep(0.6)

    for c in controllers:
        try:
            speed = random.uniform(speed_min, speed_max)
            c.set_max_speed(speed)
            dest = world.get_random_location_from_navigation()
            if dest:
                c.go_to_location(dest)
        except Exception:
            pass


def debug_show_motion(world, walkers, controllers, samples=5, pause=0.4):
    # Print some quick velocity/pos info for the first few actors to show movement
    print("[debug] sampling velocities/positions for a few actors...")
    for i in range(samples):
        for idx, w in enumerate(walkers[:6]):
            with suppress(Exception):
                vel = w.get_velocity()
                speed = math.sqrt(vel.x ** 2 + vel.y ** 2 + vel.z ** 2)
                loc = w.get_location()
                print(f"  walker[{idx}] pos=({loc.x:.1f},{loc.y:.1f}) speed={speed:.2f} m/s")
        time.sleep(pause)


def retarget_loop(client, world, controllers, interval, synchronous_mode):
    print(f"[loop] entering retarget loop (interval={interval}s) — press Ctrl+C to stop")
    try:
        while True:
            t0 = time.time()
            for c in controllers:
                with suppress(Exception):
                    dest = world.get_random_location_from_navigation()
                    if dest:
                        c.go_to_location(dest)
            # Advance the world if synchronous (one tick per loop iteration)
            if synchronous_mode:
                try:
                    world.tick()
                except Exception:
                    # fallback to client.tick if available
                    try:
                        client.get_world().tick()
                    except Exception:
                        pass
            # Wait remaining time until next iteration
            dt = time.time() - t0
            if dt < interval:
                time.sleep(interval - dt)
    except KeyboardInterrupt:
        print("[loop] interrupted by user")


def cleanup(controllers, walkers):
    print("[cleanup] stopping controllers and destroying actors")
    for c in controllers:
        with suppress(Exception):
            c.stop()
    for a in controllers + walkers:
        with suppress(Exception):
            a.destroy()
    print("[cleanup] done")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=2000)
    ap.add_argument("--count", type=int, default=30)
    ap.add_argument("--speed-min", type=float, default=1.1)
    ap.add_argument("--speed-max", type=float, default=1.6)
    ap.add_argument("--interval", type=float, default=3.0, help="seconds between retargets")
    ap.add_argument("--clear-vehicles", action="store_true", help="destroy existing vehicles before spawn")
    ap.add_argument("--debug", action="store_true", help="print debug velocities after spawn")
    args = ap.parse_args()

    client = carla.Client(args.host, args.port)
    client.set_timeout(10.0)
    
    world = client.get_world()
    original_settings = world.get_settings()
    synchronous_mode = original_settings.synchronous_mode
    
    print(f"[main] connected to CARLA server (sync={synchronous_mode})")
    
    # Clear vehicles if requested
    destroy_vehicles_if_requested(world, args.clear_vehicles)
    
    walkers = []
    controllers = []
    
    try:
        # Spawn walkers and controllers
        walkers, controllers = spawn_walkers(world, args.count, args.speed_min, args.speed_max)
        
        if not controllers:
            print("[main] no controllers spawned -> exiting")
            return
        
        # Initialize and assign destinations
        initialize_and_assign(world, controllers, args.speed_min, args.speed_max)
        
        # Debug output if requested
        if args.debug:
            debug_show_motion(world, walkers, controllers)
        
        # Enter retarget loop to keep walkers moving
        retarget_loop(client, world, controllers, args.interval, synchronous_mode)
        
    finally:
        cleanup(controllers, walkers)
        print("[main] exited")


if __name__ == "__main__":
    main()
