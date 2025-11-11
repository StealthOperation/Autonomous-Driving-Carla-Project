import argparse
import random
import time
import carla

def main(host, port, n, speed_min, speed_max):
    client = carla.Client(host, port)
    client.set_timeout(5.0)
    world = client.get_world()
    lib = world.get_blueprint_library()

    walker_bps = lib.filter('walker.pedestrian.*')
    controller_bp = lib.find('controller.ai.walker')

    if not walker_bps or controller_bp is None:
        raise RuntimeError("Walker blueprints or controller not found.")

    walkers = []
    controllers = []

    try:
        # Find N valid navmesh locations
        spawn_transforms = []
        for _ in range(n * 3):  # oversample to reduce None results
            loc = world.get_random_location_from_navigation()
            if loc is not None:
                spawn_transforms.append(carla.Transform(loc))
            if len(spawn_transforms) >= n:
                break
        if len(spawn_transforms) < n:
            raise RuntimeError(f"Could only find {len(spawn_transforms)} navmesh points for {n} walkers.")

        # Spawn walkers
        for i in range(n):
            bp = random.choice(walker_bps)
            # optional: choose male/female skeletons uniformly
            if bp.has_attribute('is_invincible'):
                bp.set_attribute('is_invincible', 'false')
            walker = world.try_spawn_actor(bp, spawn_transforms[i])
            if walker:
                walkers.append(walker)

        if not walkers:
            raise RuntimeError("Failed to spawn any walkers. Try again on a different map area.")

        # Attach controllers and send them walking
        for w in walkers:
            ctrl = world.spawn_actor(controller_bp, carla.Transform(), attach_to=w)
            controllers.append(ctrl)

        for ctrl in controllers:
            ctrl.start()
            ctrl.set_max_speed(random.uniform(speed_min, speed_max))
            # Send each to a random navigable location
            dest = world.get_random_location_from_navigation()
            if dest:
                ctrl.go_to_location(dest)

        print(f"Spawned {len(walkers)} walkers with controllers. Letting them stroll…")
        # Let them walk; Ctrl+C to stop earlier
        time.sleep(30)

    finally:
        # Clean up nicely
        for ctrl in controllers:
            try:
                ctrl.stop()
            except:
                pass
        for actor in controllers + walkers:
            try:
                actor.destroy()
            except:
                pass
        print("Cleaned up walkers/controllers.")

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=2000)
    ap.add_argument("--count", type=int, default=30)
    ap.add_argument("--speed-min", type=float, default=1.1)  # m/s
    ap.add_argument("--speed-max", type=float, default=1.6)  # m/s
    args = ap.parse_args()
    main(args.host, args.port, args.count, args.speed_min, args.speed_max)
