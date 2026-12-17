"""OpenTide shore defaults (MIT).
Only fills in what a shot did NOT set itself. OT_KIT_DEFAULTS=0 switches all of it off.

Named foam-motion dials (metres, seconds). Measure them per shot with ot_foam_motion_slice.py, see Docs/SHORE.md:
  OT_FOAM_FRONT_SPEED  0.85  how fast foam lines run in toward the beach
  OT_FOAM_RING_SPEED   0.75  how fast rings spread from the boulder
  OT_FOAM_RING_X/_Y    boulder position (taken from SW_BOULDER if set)
  OT_FOAM_SPLIT_Y      seaward of this y foam follows the fronts, shoreward it follows the rings (boulder y - 9 m)
  OT_FOAM_AMOUNT       0.22  lower = more foam (0.22 = plenty of white water, 0.40 = lighter, 0.56 = thin patches)"""
import os


def apply(env=os.environ):
    if env.get("OT_KIT_DEFAULTS", "1") == "0": return {"kit_defaults": "off"}
    done = {}

    def d(k, v):
        if k not in env: env[k] = str(v); done[k] = str(v)
    grid = float(env.get("SW_GRID", "20")); res = env.get("SW_RES", "512"); swell = bool(env.get("SW_SRC") and env.get("SW_SRCSINE"))
    if env.get("SW_BARE") != "1" and not env.get("SW_LAND"): d("SW_BASEMAP", "/Engine/Maps/Templates/OpenWorld")
    d("SWL_SANDDEEP", "-80,-190,0.008,0.035,0.07")
    if swell and env.get("SW_SRCFILL", "1") != "0":
        ox, oy, top, sx, sy, sz = [float(v) for v in env["SW_SRC"].split(",")]; front = oy + sy / 2; back = -grid * 50.0
        if oy - sy / 2 > back + 1.0 and front < 0:
            env["SW_SRC"] = "%g,%g,%g,%g,%g,%g" % (ox, (front + back) / 2, top, max(sx, grid * 100.0), front - back, max(sz, 1000.0)); done["SW_SRC"] = env["SW_SRC"]
    d("SWL_RES", res); d("SWL_GRIDCM", "%g" % (grid * 20.0)); d("SWL_GRIDM", "%g" % grid)
    d("SWL_BICUBIC", 1); d("SWL_FOAMAA", 1); d("SWL_FOAMC", "[0.90,0.95,0.94]"); d("SWL_FOAMOP", 0.92)
    a = float(env.get("OT_FOAM_AMOUNT", "0.22")); d("SWL_LACE0", "%g" % a); d("SWL_LACE1", "%g" % (a + 0.34)); d("SWL_LACEFILM", 0.36)
    if swell and "SWL_LACEWAVE" not in env:
        b = env.get("SW_BOULDER"); bx, by = [float(v) / 100.0 for v in b.split(",")[:2]] if b else (0.0, 0.0)
        rx = float(env.get("OT_FOAM_RING_X", bx)); ry = float(env.get("OT_FOAM_RING_Y", by))
        split = env.get("OT_FOAM_SPLIT_Y", "%g" % (ry - 9.0) if (b or "OT_FOAM_RING_Y" in env) else "1000")
        d("SWL_LACEWAVE", "%s,%s,%s,%g,%g" % (env.get("OT_FOAM_FRONT_SPEED", "0.85"), split, env.get("OT_FOAM_RING_SPEED", "0.75"), rx, ry))
    return done
