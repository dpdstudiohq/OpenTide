"""Builds the shore water system in YOUR project from Epic's Niagara Fluids shallow-water template (MIT script; the result is Epic-derived).

The system is a copy of Grid2D_SW_ParticleCollisions plus Epic's Grid2D_SW_Source module, whose box is linked to User parameters,
so a shot can hold water at the seaward edge and move it up and down to make a swell. Nothing from Epic ships with OpenTide."""
import unreal as E

TEMPLATE = "/NiagaraFluids/Templates/Liquid/2D/Systems/ShallowWater/Grid2D_SW_ParticleCollisions"
SOURCE_MODULE = "/NiagaraFluids/Modules/Grid2D/ShallowWater/Grid2D_SW_Source"
EMITTER = "ShallowWaterEmitter"
LINKS = (("UnitToWorld", "Emitter.Grid2D_CreateUnitToWorldTransform.UnitToWorld"), ("WorldToLocal", "Emitter.Grid2D_CreateUnitToWorldTransform.WorldToLocal"),
         ("dt", "Emitter.SimDt"), ("BoxOrigin", "User.OT_SrcOrigin"), ("BoxSize", "User.OT_SrcSize"), ("AngleAroundZ", "User.OT_SrcAngle"),
         ("Velocity", "User.OT_SrcVel"), ("VelocityMagnitude", "User.OT_SrcVelMag"), ("WorldEmitBoundsNoiseMult", "User.OT_SrcNoiseMult"),
         ("WorldEmitBoundsNoiseScale", "User.OT_SrcNoiseScale"), ("WorldEmitBoundsNoiseSpeed", "User.OT_SrcNoiseSpeed"))


def build_system(dest="/Game/OpenTide/Shore", name="NS_OT_ShoreWater"):
    eal = E.EditorAssetLibrary; path = f"{dest}/{name}"
    if not hasattr(E, "OTNiagaraLibrary"): raise RuntimeError("OpenTide shore: the plugin's C++ module (OT_KitTools) is not loaded. Compile the plugin first (README.md, Install).")
    if not eal.does_asset_exist(TEMPLATE): raise RuntimeError("OpenTide shore: enable Epic's Niagara Fluids plugin and restart the editor.")
    lib = E.OTNiagaraLibrary
    if eal.does_asset_exist(path):
        if "Grid2D_SW_Source" in lib.describe_system_stages(eal.load_asset(path)): return path
        raise RuntimeError(f"OpenTide shore: {path} exists but is incomplete. Delete it and run again.")
    eal.duplicate_asset(TEMPLATE, path); system = eal.load_asset(path)
    fn = lib.add_module_to_stage(system, EMITTER, "Pre Sim", eal.load_asset(SOURCE_MODULE), -1)
    if fn.startswith("FAIL"): raise RuntimeError("OpenTide shore: adding the source module failed: " + fn)
    log = [lib.link_module_input(system, EMITTER, fn, i, p) for i, p in LINKS]
    log += [lib.set_module_input_literal(system, EMITTER, fn, i, v) for i, v in (("Sink", "false"), ("AdditiveVelocity", "true"), ("UseArrays", "false"))]
    bad = [str(x) for x in log if str(x).startswith("FAIL")]
    if bad: raise RuntimeError("OpenTide shore: " + "; ".join(bad))
    lib.compile_system(system); eal.save_loaded_asset(system)
    return path
