"""OpenTide Water Kit (MIT). Run inside the Unreal Editor's Python.
    import opentide
    opentide.build_materials()
    opentide.build_test_map()
    opentide.wake_from_points(points, water_z_cm, name)        # points: [(t_sec, x_cm, y_cm), ...]
    opentide.wake_from_sequence(seq_path, actor_label, water_z_cm)
"""
from .kit import (no_nanite, build_materials, build_test_map, wake_from_points, wake_from_sequence, add_time_track, rim_decal,  # noqa: F401
                  water_mid, ROOT)
