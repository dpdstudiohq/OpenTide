"""OpenTide shore water (MIT). In the editor: Tools > OpenTide > Build shore example, or in Python:
    import opentide.shore as shore
    shore.build_example()        # everything: water system, materials, beach level, camera, 20 s sequence, render preset
    shore.change_look({"OT_FOAM_AMOUNT": "0.40"})   # new foam or colour dials on the finished example
    shore.build_water()          # only the water system and materials, for your own level
Settings are SW_* / SWL_* / OT_* names (Docs/SHORE.md); pass them as a dict: shore.build_example({"OT_FOAM_AMOUNT": "0.40"})"""
import contextlib, os, runpy

HERE = os.path.dirname(os.path.abspath(__file__)); RES = os.path.normpath(os.path.join(HERE, "..", "..", "..", "..", "Resources", "Shore")).replace("\\", "/")
DEST = "/Game/OpenTide/Shore"
LOOK = {  # the look of the example: clear turquoise shallows, deep blue sea, white lacy foam
    "SWL_CELLM": "1.25", "SWL_LINEW": "0.095", "SWL_LINEVAR": "0.45", "SWL_JUNC": "2.4", "SWL_WARP": "0.30", "SWL_CAUSTICK": "11.0", "SWL_STREAK": "0.25",
    "SWL_GRIDHALF": "9600", "SWL_EDGEH": "2200", "SWL_EDGEF": "3600", "SWL_CALM": "1", "SWL_WAKEK": "0", "SWL_RIPK": "0",
    "SWL_RIPDEC": "0.4", "SWL_FACETK": "2.5", "SWL_FACETG": "0.7", "SWL_RIPBRK": "1", "SWL_FARSPEC": "0.16", "SWL_FARROUGH": "0.08",
    "SWL_FARCHOP": "0.05", "SWL_FARCOL": "[0.012,0.05,0.12]", "SWL_NEARCOL": "[0.01,0.07,0.08]", "SWL_RIPL": "0.38", "SWL_CHOPNEAR": "0.4", "SWL_RIPN": "1.0",
    "SWL_RIPREFR": "3.0", "SWL_NORMFAR": "4000", "SWL_CAUFAR": "3500", "SWL_FAROCT": "9000", "SWL_SANDKH": "[0.60,0.53,0.30]", "SWL_SANDGAIN": "0.45",
    "SWL_F0": "0.10", "SWL_F1": "0.28", "SWL_LACE": "1", "SWL_SCAT": "[0.00003,0.00020,0.00016]", "SWL_ABS": "[0.0040,0.0010,0.0014]", "SWL_BARS": "1",
    "SWL_SIMFOAM": "1", "SWL_RUNNERFOAM": "0", "SWL_EDGECM": "3.0", "SWL_SLPK": "6.0", "SWL_BUB": "0.6", "SWL_LAPK": "0.8",
    "SWL_SWARP": "1.0", "SWL_SWAVE": "6.0", "SWL_COMB": "0.6", "SWL_WW": "1.0", "SWL_FAREDGE": "-2600,700",
}


@contextlib.contextmanager
def settings(values):
    """Set the environment names for one build, then put everything back."""
    old = dict(os.environ)
    try:
        os.environ.update({k: str(v) for k, v in values.items()}); yield
    finally:
        os.environ.clear(); os.environ.update(old)


def build_look(values=None):
    with settings({**LOOK, "OT_SHORE_RES": RES, "OT_SHORE_DEST": DEST, **(values or {})}):
        rep = runpy.run_path(os.path.join(HERE, "look.py")).get("OT_REPORT", {})
    if rep.get("err"): raise RuntimeError("OpenTide shore look failed:\n" + rep["err"])
    return rep


def build_water(values=None):
    from . import water
    path = water.build_system(DEST); return {"system": path, "look": build_look(values)}


def change_look(values=None):
    """New foam or colour dials for the finished example, e.g. change_look({"OT_FOAM_AMOUNT": "0.40"}). Starts from the default look each time."""
    from . import example
    return example.restyle(values or {})


def build_example(values=None):
    from . import example
    return example.build(values or {})
