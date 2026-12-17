"""OpenTide Water Kit core (MIT). Everything is generated from code so the kit stays open and reproducible."""
import math, os
import unreal as E

ROOT = "/Game/OpenTide"   # everything the kit makes goes into the user's project, never into the plugin folder
MAT = ROOT + "/Materials"
PLUGIN_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
AT = E.AssetToolsHelpers.get_asset_tools()
MEL = E.MaterialEditingLibrary
EAL = E.EditorAssetLibrary
MP = E.MaterialProperty
FOAM_TEX = "/Water/Textures/Foam/T_WaterFlow_01_Foam_Tiled"
WAVE_TEX = "/Water/Textures/Normals/T_Water_TilingNormal_Waves_02"
SLW_LOG = []
STRENGTH = None                                 # debug: override the wake opacity
DEBUG_N = 0.0                                   # 1 = wake shows its raw froth noise (debug)
LIFT_CM = 12.0                                  # ribbon height over the still surface: at 1.5 cm it dipped under the waves and the water refracted it into cream slabs on the floor
TAPER_PTS = 8.0                                 # wake ribbon end taper, in ~40 cm samples
STENCIL = 77                                    # custom stencil value the AI-mask pass looks for


# ---------------------------------------------------------------- material helpers
def _new(path, cls=E.Material, factory=None):
    """create the asset, or REUSE it if it exists (materials: cleared graph; instances: as is) so references
    from levels and material instances stay valid when the kit is rebuilt"""
    folder, name = path.rsplit("/", 1)
    if EAL.does_asset_exist(path):
        a = EAL.load_asset(path)
        if isinstance(a, E.Material):
            MEL.delete_all_material_expressions(a); return a
        if isinstance(a, E.MaterialInstanceConstant): return a
        EAL.delete_asset(path)
    return AT.create_asset(name, folder, cls, factory or E.MaterialFactoryNew())


def _x(m, cls, x, y, **kw):
    e = MEL.create_material_expression(m, cls, x, y)
    for k, v in kw.items(): e.set_editor_property(k, v)
    return e


def _c(m, v, x=-900, y=0):
    if isinstance(v, (int, float)): return _x(m, E.MaterialExpressionConstant, x, y, r=float(v))
    return _x(m, E.MaterialExpressionConstant3Vector, x, y, constant=E.LinearColor(v[0], v[1], v[2], 1.0))


def _sp(m, name, v, x=-1100, y=0):
    """scalar parameter (tunable per material instance)"""
    return _x(m, E.MaterialExpressionScalarParameter, x, y, parameter_name=name, default_value=float(v))


def _vp(m, name, v, x=-1100, y=0):
    return _x(m, E.MaterialExpressionVectorParameter, x, y, parameter_name=name, default_value=E.LinearColor(*v))


def _custom(m, code, ins, out=E.CustomMaterialOutputType.CMOT_FLOAT1, x=-500, y=0):
    c = _x(m, E.MaterialExpressionCustom, x, y, code=code, output_type=out)
    cis = []
    for n, _ in ins:
        ci = E.CustomInput(); ci.set_editor_property("input_name", n); cis.append(ci)
    c.set_editor_property("inputs", cis)
    for n, (src, pin) in ins: MEL.connect_material_expressions(src, pin, c, n)
    return c


def _time(m, x=-1300, y=-300):
    """kit time: the OT_Time value of MPC_OpenTide (driven by the Level Sequence, so renders are deterministic)"""
    mpc = EAL.load_asset(MAT + "/MPC_OpenTide")
    return _x(m, E.MaterialExpressionCollectionParameter, x, y, collection=mpc, parameter_name="OT_Time")


def _tex(m, path, uv, x, y, normal=False):
    t = _x(m, E.MaterialExpressionTextureSample, x, y, texture=EAL.load_asset(path))
    if normal: t.set_editor_property("sampler_type", E.MaterialSamplerType.SAMPLERTYPE_NORMAL)
    MEL.connect_material_expressions(uv, "", t, "UVs")
    return t


def _done(m):
    MEL.recompile_material(m); EAL.save_loaded_asset(m); return m


# ---------------------------------------------------------------- materials
def _mpc():
    p = MAT + "/MPC_OpenTide"
    if EAL.does_asset_exist(p): return EAL.load_asset(p)
    c = AT.create_asset("MPC_OpenTide", MAT, E.MaterialParameterCollection, E.MaterialParameterCollectionFactoryNew())
    sp = E.CollectionScalarParameter(); sp.set_editor_property("parameter_name", "OT_Time"); sp.set_editor_property("default_value", 0.0)
    c.set_editor_property("scalar_parameters", [sp]); EAL.save_loaded_asset(c); return c


FLOW_UV = """
float ph = frac(T * Rate + Ofs);
return WP.xy / Scale - Flow.xy * ph * Rate * 0.0 - Flow.xy * ph;
"""


def m_water():
    """Single Layer Water surface: wave normals, physical shallow->deep colour, EDGE FOAM (mesh distance fields),
    FLOW FOAM (two-phase advected foam texture along FlowDir), all tunable by material-instance parameters."""
    m = _new(MAT + "/M_OT_Water"); m.set_editor_property("shading_model", E.MaterialShadingModel.MSM_SINGLE_LAYER_WATER)
    wp = _x(m, E.MaterialExpressionWorldPosition, -1700, 0); T = _time(m)
    # waves
    def pan(scale, sx, sy, y):
        tc = _x(m, E.MaterialExpressionTextureCoordinate, -1500, y, u_tiling=scale, v_tiling=scale)
        pn = _x(m, E.MaterialExpressionPanner, -1300, y, speed_x=sx, speed_y=sy); MEL.connect_material_expressions(tc, "", pn, "Coordinate")
        return _tex(m, WAVE_TEX, pn, -1100, y, True)
    a, b = pan(1.3, 0.012, 0.007, 900), pan(3.1, -0.009, 0.015, 1100)
    add = _x(m, E.MaterialExpressionAdd, -900, 1000); MEL.connect_material_expressions(a, "", add, "A"); MEL.connect_material_expressions(b, "", add, "B")
    flat = _x(m, E.MaterialExpressionLinearInterpolate, -700, 1000)
    MEL.connect_material_expressions(add, "", flat, "A"); MEL.connect_material_expressions(_c(m, (0, 0, 1), -900, 1150), "", flat, "B")
    MEL.connect_material_expressions(_sp(m, "WaveFlatten", 0.7, -900, 1250), "", flat, "Alpha")
    MEL.connect_material_property(flat, "", MP.MP_NORMAL)
    # flow foam: two phases of the foam texture advected along FlowDir, cross-faded
    flow = _vp(m, "FlowDir", (0.0, 0.0, 0.0, 0.0), -1500, -600); fscale = _sp(m, "FoamScale", 600.0, -1500, -500)
    rate = _sp(m, "FlowRate", 0.25, -1500, -400)
    uvs = []
    for k, ofs in enumerate((0.0, 0.5)):
        u = _custom(m, "float ph = frac(T * Rate + Ofs); return WP.xy / Scale - Flow.xy * ph;",
                    [("WP", (wp, "")), ("T", (T, "")), ("Rate", (rate, "")), ("Ofs", (_c(m, ofs, -1500, -300 + 60 * k), "")),
                     ("Scale", (fscale, "")), ("Flow", (flow, ""))], E.CustomMaterialOutputType.CMOT_FLOAT2, -1200, -650 + 200 * k)
        uvs.append(_tex(m, FOAM_TEX, u, -950, -650 + 200 * k))
    edge_w = _sp(m, "EdgeFoamWidth", 60.0, -1000, -200); amt = _sp(m, "FlowFoamAmount", 0.35, -1000, -120)
    dist = _x(m, E.MaterialExpressionDistanceToNearestSurface, -1000, -50)
    foam = _custom(m, """
float ph = frac(T * Rate);
float w = abs(1.0 - 2.0 * ph);
float f = lerp(A, B, w);
float lap = 0.75 + 0.25 * sin(T * 1.6 + f * 5.0);
float edge = (1.0 - smoothstep(0.0, EdgeW * lap, D)) * smoothstep(0.25, 0.75, f + 0.35);
float flow = smoothstep(0.55, 0.85, f) * Amt;
return saturate(max(edge, flow));""",
                   [("A", (uvs[0], "R")), ("B", (uvs[1], "R")), ("T", (T, "")), ("Rate", (rate, "")), ("D", (dist, "")),
                    ("EdgeW", (edge_w, "")), ("Amt", (amt, ""))], x=-650, y=-400)
    bc = _x(m, E.MaterialExpressionMultiply, -350, -400); MEL.connect_material_expressions(foam, "", bc, "A")
    MEL.connect_material_expressions(_vp(m, "FoamColor", (0.85, 0.88, 0.88, 1.0), -650, -250), "", bc, "B")
    MEL.connect_material_property(bc, "", MP.MP_BASE_COLOR)
    rough = _x(m, E.MaterialExpressionLinearInterpolate, -350, -200)
    MEL.connect_material_expressions(_c(m, 0.035, -650, -150), "", rough, "A"); MEL.connect_material_expressions(_c(m, 0.6, -650, -100), "", rough, "B")
    MEL.connect_material_expressions(foam, "", rough, "Alpha"); MEL.connect_material_property(rough, "", MP.MP_ROUGHNESS)
    MEL.connect_material_property(_c(m, 0.0, -350, 0), "", MP.MP_OPACITY)
    out = _x(m, E.MaterialExpressionSingleLayerWaterMaterialOutput, 0, 400)
    SLW_LOG[:] = [MEL.connect_material_expressions(_vp(m, "Scattering", (0.0002, 0.0008, 0.0007, 1), -350, 300), "", out, "ScatteringCoefficients"),
                  MEL.connect_material_expressions(_vp(m, "Absorption", (0.008, 0.0016, 0.0012, 1), -350, 400), "", out, "AbsorptionCoefficients"),
                  MEL.connect_material_expressions(_c(m, 0.1, -350, 500), "", out, "PhaseG"),
                  MEL.connect_material_expressions(_c(m, 1.0, -350, 560), "", out, "ColorScaleBehindWater")]
    return _done(m)


WAKE = """
// a = seconds since the STERN passed (UV.x is when the hull centre passed; BowT = half the hull's transit time)
float a = T - UV.x - BowT;
float across = abs(UV.y - 0.5) * 2.0;
float H = HullW;                                            // hull half-width as a fraction of the ribbon half-width
float g = saturate(max(a, 0.0) / Spread);
float dist = max(a, 0.0) * Spd;                             // cm behind the stern
float w = clamp(H + dist * tan(radians(Ang)) / HalfW, H, 0.97);       // visible arms: the kit angle (planing craft ~10-12 deg)
float wo = clamp(H + dist * 0.3541 / HalfW, H, 0.97);                 // faint outer Kelvin arms at 19.5 deg
float d = saturate(a / Life);
float n = saturate((N1 * 0.40 + N2 * 0.35 + N3 * 0.25 - 0.5) * 2.4 + 0.5);    // the 3-noise average sits near 0.5: stretch it or the froth reads solid
float brk = smoothstep(0.30, 0.62, N0 + 0.25 * sin(UV.x * 5.1 + N1 * 4.0));
float pulse = 0.75 + 0.25 * sin(T * 9.0 + UV.x * 3.0) * sin(T * 5.3);
// stern churn: widest and whitest right at the stern (about hull width), dying out over ~1.5 s
float cw = H * 1.15 + 0.08 * g;
float churn = (1.0 - smoothstep(cw * 0.55, cw, across)) * (1.0 - smoothstep(0.0, 0.55, a)) * step(0.0, a) * smoothstep(0.40 + 0.5 * saturate(a / 0.55), 0.62 + 0.3 * saturate(a / 0.55), n) * pulse;   // whitest right at the stern, tearing apart within ~0.5 s
// centre: white near the stern, fading to green-white streaks that run along the path
float streak = 0.5 + 0.5 * sin(across * 42.0 + N1 * 6.0 + N2 * 3.0);
float tw = min(H * (1.0 + 0.6 * g), w);                     // turbulent centre: about hull width, widening slowly (NOT the whole V)
float centre = (1.0 - smoothstep(tw * 0.55, tw, across)) * lerp(0.85, 0.30 * streak, saturate(a / 1.2)) * (1.0 - 0.7 * d) * step(0.0, a);
// crest arms: peel off the hull sides from mid-hull, then ride the V edge, thinning and fading
float cpos = w;
float arm = exp(-(((across - cpos) / (0.025 + 0.05 * g)) * ((across - cpos) / (0.025 + 0.05 * g)))) * saturate((a + BowT) / max(BowT * 0.6, 0.01)) * step(-BowT, a)
          * (0.95 - 0.55 * g) * (1.0 - smoothstep(0.80, 1.0, across));
// a little white along the hull sides at the waterline (bow to stern)
float outer = exp(-(((across - wo) / (0.02 + 0.03 * g)) * ((across - wo) / (0.02 + 0.03 * g)))) * step(0.0, a) * 0.35 * (1.0 - 0.6 * g) * (1.0 - smoothstep(0.85, 1.0, across));
float side = exp(-(((across - H) / 0.02) * ((across - H) / 0.02))) * step(-2.0 * BowT, a) * step(a, 0.0) * 0.6;
float shape = max(max(max(centre * 0.7, arm), side), outer) * lerp(0.15, 1.0, brk);
float foam = shape * smoothstep(0.66 + 0.25 * d, 0.80 + 0.2 * d, n) * (0.55 + 0.45 * N3);   // lacy: about half the area is open water
float main = foam * step(a, Life * 1.2) * step(-2.0 * BowT, a);
if (Dbg > 11.5) return smoothstep(0.66 + 0.25 * d, 0.80 + 0.2 * d, n);
if (Dbg > 10.5) return brk;
if (Dbg > 9.5) return shape;
if (Dbg > 8.5) return main;
if (Dbg > 7.5) return outer;
if (Dbg > 6.5) return churn;
if (Dbg > 5.5) return centre;
if (Dbg > 4.5) return arm;
if (Dbg > 3.5) return 0.1 + 0.8 * frac(UV.x * 0.5);   // debug 4: the ribbon's pass-time coordinate alone
if (Dbg > 2.5) return 0.1 + 0.8 * frac(T * 0.5);      // debug 3: the clock alone (whole ribbon one value, changing per frame)
if (Dbg > 1.5) return a < 0.0 ? 0.15 : 0.35 + 0.65 * frac(a * 0.5);   // debug 2: clock check (dim ahead of the stern, 2 s ramps behind)
return Dbg > 0.5 ? n : saturate(max(main, churn));
"""


def m_wake():
    """Wake foam ribbon. UV0.x = time the boat passed that point (s), UV0.y = across 0..1. White water at the hull,
    widening and dissolving with age (Spread s to reach full width, Life s to dissolve)."""
    m = _new(MAT + "/M_OT_WakeFoam"); m.set_editor_property("blend_mode", E.BlendMode.BLEND_TRANSLUCENT)
    m.set_editor_property("translucency_lighting_mode", E.TranslucencyLightingMode.TLM_SURFACE_PER_PIXEL_LIGHTING)
    wp = _x(m, E.MaterialExpressionWorldPosition, -1500, 300); uv = _x(m, E.MaterialExpressionTextureCoordinate, -1500, 0)
    n1 = _x(m, E.MaterialExpressionNoise, -1200, 300, scale=0.012, levels=4, output_min=0.0, output_max=1.0)
    n2 = _x(m, E.MaterialExpressionNoise, -1200, 450, scale=0.05, levels=3, output_min=0.0, output_max=1.0)
    n0 = _x(m, E.MaterialExpressionNoise, -1200, 150, scale=0.003, levels=2, output_min=0.0, output_max=1.0)
    n3 = _x(m, E.MaterialExpressionNoise, -1200, 520, scale=0.18, levels=2, output_min=0.0, output_max=1.0)
    for nn in (n0, n1, n2, n3): MEL.connect_material_expressions(wp, "", nn, "Position")
    f = _custom(m, WAKE, [("UV", (uv, "")), ("T", (_time(m), "")), ("N0", (n0, "")), ("N1", (n1, "")), ("N2", (n2, "")), ("N3", (n3, "")),
                          ("Spread", (_sp(m, "SpreadTime", 1.2, -1200, 600), "")), ("Life", (_sp(m, "LifeTime", 7.0, -1200, 680), "")),
                          ("BowT", (_sp(m, "BowLead", 0.12, -1200, 760), "")), ("HullW", (_sp(m, "HullW", 0.23, -1200, 840), "")), ("Dbg", (_sp(m, "DebugN", 0.0, -1200, 920), "")), ("Ang", (_sp(m, "WakeAngle", 19.5, -1200, 1000), "")),
                          ("Spd", (_sp(m, "SpeedCmS", 2000.0, -1200, 1080), "")), ("HalfW", (_sp(m, "HalfWidthCm", 450.0, -1200, 1160), ""))])
    op = _x(m, E.MaterialExpressionMultiply, -250, 0); MEL.connect_material_expressions(f, "", op, "A")
    MEL.connect_material_expressions(_sp(m, "Strength", 0.85, -500, 150), "", op, "B")
    MEL.connect_material_property(op, "", MP.MP_OPACITY)
    MEL.connect_material_property(_vp(m, "FoamColor", (0.92, 0.95, 0.95, 1), -500, 250), "", MP.MP_BASE_COLOR)
    MEL.connect_material_property(_c(m, 1.0, -500, 350), "", MP.MP_ROUGHNESS)
    MEL.connect_material_property(_c(m, 0.0, -500, 420), "", MP.MP_SPECULAR)     # surface-lit translucency adds specular regardless of opacity: the whole ribbon shone as a sheet
    return _done(m)


def m_spill():
    """Water sheet pouring over a lip: foam streaks flowing along UV v, clear-ish teal gaps, soft side edges."""
    m = _new(MAT + "/M_OT_Spill"); m.set_editor_property("blend_mode", E.BlendMode.BLEND_TRANSLUCENT)
    m.set_editor_property("translucency_lighting_mode", E.TranslucencyLightingMode.TLM_SURFACE_PER_PIXEL_LIGHTING)
    m.set_editor_property("two_sided", True)
    uv = _x(m, E.MaterialExpressionTextureCoordinate, -1500, 0); T = _time(m)
    sp = _sp(m, "FlowSpeed", 1.1, -1500, 150); st = _vp(m, "StreakScale", (2.0, 0.6, 0, 0), -1500, 250)
    u1 = _custom(m, "return float2(UV.x * S.x, UV.y * S.y - T * Spd);", [("UV", (uv, "")), ("T", (T, "")), ("Spd", (sp, "")), ("S", (st, ""))],
                 E.CustomMaterialOutputType.CMOT_FLOAT2, -1200, 0)
    u2 = _custom(m, "return float2(UV.x * S.x * 1.7 + 0.31, UV.y * S.y * 1.9 - T * Spd * 1.45);", [("UV", (uv, "")), ("T", (T, "")), ("Spd", (sp, "")), ("S", (st, ""))],
                 E.CustomMaterialOutputType.CMOT_FLOAT2, -1200, 200)
    a, b = _tex(m, FOAM_TEX, u1, -950, 0), _tex(m, FOAM_TEX, u2, -950, 200)
    f = _custom(m, """
float s = max(A, B * 0.85);
float side = smoothstep(0.0, 0.12, UV.x) * smoothstep(1.0, 0.88, UV.x);
float thick = 0.45 + 0.55 * smoothstep(0.0, 0.5, UV.y);
return saturate((0.35 + 0.65 * s) * side * thick);""", [("A", (a, "R")), ("B", (b, "R")), ("UV", (uv, ""))], x=-650, y=100)
    MEL.connect_material_property(f, "", MP.MP_OPACITY)
    col = _x(m, E.MaterialExpressionLinearInterpolate, -350, 300)
    MEL.connect_material_expressions(_vp(m, "WaterTint", (0.35, 0.62, 0.62, 1), -650, 300), "", col, "A")
    MEL.connect_material_expressions(_vp(m, "FoamColor", (0.93, 0.96, 0.96, 1), -650, 380), "", col, "B")
    MEL.connect_material_expressions(a, "R", col, "Alpha"); MEL.connect_material_property(col, "", MP.MP_BASE_COLOR)
    MEL.connect_material_property(_c(m, 0.45, -350, 450), "", MP.MP_ROUGHNESS)
    return _done(m)


def m_churn():
    """Churn foam where a fall hits water: thick white core rolling outward in rings, thinning to lace at the rim."""
    m = _new(MAT + "/M_OT_Churn"); m.set_editor_property("blend_mode", E.BlendMode.BLEND_TRANSLUCENT)
    m.set_editor_property("translucency_lighting_mode", E.TranslucencyLightingMode.TLM_SURFACE_PER_PIXEL_LIGHTING)
    uv = _x(m, E.MaterialExpressionTextureCoordinate, -1500, 0); T = _time(m)
    pol = []
    for k, (rep, spd) in enumerate(((3.0, 0.32), (5.0, 0.5))):
        u = _custom(m, "float2 p = UV - 0.5; float r = length(p) * 2.0; float a = atan2(p.y, p.x) / 6.2831853 + 0.5;"
                       " return float2(a * Rep, r * 1.6 - T * Spd);",
                    [("UV", (uv, "")), ("T", (T, "")), ("Rep", (_c(m, rep, -1500, 200 + 60 * k), "")), ("Spd", (_c(m, spd, -1500, 400 + 60 * k), ""))],
                    E.CustomMaterialOutputType.CMOT_FLOAT2, -1200, 200 * k)
        pol.append(_tex(m, FOAM_TEX, u, -950, 200 * k))
    f = _custom(m, """
float r = length(UV - 0.5) * 2.0;
float s = max(A, B * 0.8);
float dens = 1.0 - smoothstep(0.25, 1.0, r);
float core = 1.0 - smoothstep(0.0, 0.3, r);
return saturate(max(core * 0.95, dens * smoothstep(0.25 + 0.5 * r, 0.75 + 0.2 * r, s + 0.3 * dens)) * Amount);""",
                [("UV", (uv, "")), ("A", (pol[0], "R")), ("B", (pol[1], "R")), ("Amount", (_sp(m, "Amount", 1.0, -900, 450), ""))], x=-650, y=100)
    MEL.connect_material_property(f, "", MP.MP_OPACITY)
    MEL.connect_material_property(_vp(m, "FoamColor", (0.93, 0.96, 0.96, 1), -650, 300), "", MP.MP_BASE_COLOR)
    MEL.connect_material_property(_c(m, 0.6, -650, 380), "", MP.MP_ROUGHNESS)
    return _done(m)


RIM = """
float2 p = (WP.xy - Pool.xy) / max(float2(Pool.z, PoolB), 1.0);
float r = max(length(p), 0.05);
float e = length(WP.xy - Pool.xy) * (1.0 - 1.0 / r);
float d = WP.z - WaterZ;
float up = step(-2.0, d);
float amt = saturate(N2 * 2.2 - 0.45);
float wtop = 40.0 + 260.0 * amt * amt + 60.0 * N1;
float wet = pow(saturate(1.0 - e / wtop), 1.6) * up * (0.35 + 0.65 * amt) * lerp(0.75, 1.0, N1);
float spk = smoothstep(0.66, 0.8, N1) * (1.0 - smoothstep(120.0, 380.0, e)) * up * amt;
wet = max(wet, spk * 0.6);
float tint = (1.0 - smoothstep(10.0 + 25.0 * N2, 35.0 + 40.0 * N2, e)) * step(-5.0, e) * up * saturate(N2 * 2.4 - 0.7 + N1 * 0.6) * 0.6;
float lap = 35.0 + 25.0 * sin(T * 1.3 + N2 * 14.0 + WP.x * 0.004 + WP.y * 0.003);
float fl = 0.5 + 0.5 * sin(T * 2.3 + N2 * 47.0 + N1 * 23.0);
float foam = (1.0 - smoothstep(lap * 0.3, lap, e)) * step(-5.0, e) * up * step(0.62, N1) * smoothstep(0.35, 0.9, fl);
float shelf = (1.0 - smoothstep(0.0, 320.0, -e)) * (1.0 - up);
"""


def m_rim():
    """Wet waterline decal (one per pool; pool = ellipse PoolXYAB in cm, WaterZ in cm): damp darkening fading upward,
    broken mineral line, lapping foam flecks, pale underwater shelf. LINEAR colours (see docs)."""
    m = _new(MAT + "/M_OT_RimDecal"); m.set_editor_property("material_domain", E.MaterialDomain.MD_DEFERRED_DECAL)
    m.set_editor_property("blend_mode", E.BlendMode.BLEND_TRANSLUCENT)
    wp = _x(m, E.MaterialExpressionWorldPosition, -1500, 0)
    n1 = _x(m, E.MaterialExpressionNoise, -1200, 100, scale=0.02, levels=3, output_min=0.0, output_max=1.0)
    n2 = _x(m, E.MaterialExpressionNoise, -1200, 300, scale=0.004, levels=3, output_min=0.0, output_max=1.0)
    MEL.connect_material_expressions(wp, "", n1, "Position"); MEL.connect_material_expressions(wp, "", n2, "Position")
    pool = _vp(m, "PoolXYAB", (0, 0, 1000, 1000), -1200, 500)
    ins = [("WP", (wp, "")), ("N1", (n1, "")), ("N2", (n2, "")), ("T", (_time(m), "")),
           ("Pool", (pool, "")), ("PoolB", (pool, "A")), ("WaterZ", (_sp(m, "WaterZ", 0.0, -1200, 600), ""))]
    col = _custom(m, RIM + """
float3 algae = lerp(float3(0.42, 0.30, 0.12), float3(0.10, 0.24, 0.17), N1);
float3 c = lerp(float3(0.24, 0.22, 0.19), algae, tint);
if (up < 0.5) c = float3(0.85, 0.84, 0.74);
return lerp(c, float3(0.92, 0.95, 0.95), foam);""", ins, E.CustomMaterialOutputType.CMOT_FLOAT3, -500, 0)
    op = _custom(m, RIM + """
float o = max(wet * 0.42, tint * 0.6);
if (up < 0.5) o = shelf * 0.7;
return max(o, foam * 0.85);""", ins, x=-500, y=300)
    rg = _custom(m, RIM + """
float rr = lerp(0.7, 0.12, saturate(wet + tint));
if (up < 0.5) rr = 0.5;
return lerp(rr, 0.6, foam);""", ins, x=-500, y=600)
    MEL.connect_material_property(col, "", MP.MP_BASE_COLOR); MEL.connect_material_property(op, "", MP.MP_OPACITY)
    MEL.connect_material_property(rg, "", MP.MP_ROUGHNESS)
    return _done(m)


def m_mask():
    """AI-paint mask pass: post-process, white where custom stencil == 77 (water/foam), black elsewhere."""
    m = _new(MAT + "/M_OT_MaskPP"); m.set_editor_property("material_domain", E.MaterialDomain.MD_POST_PROCESS)
    m.set_editor_property("blendable_location", E.BlendableLocation.BL_SCENE_COLOR_AFTER_TONEMAPPING)
    st = _x(m, E.MaterialExpressionSceneTexture, -800, 0, scene_texture_id=E.SceneTextureId.PPI_CUSTOM_STENCIL)
    c = _custom(m, "float v = abs(S.r - %d.0) < 0.5 ? 1.0 : 0.0; return float3(v, v, v);" % STENCIL, [("S", (st, "Color"))],
                E.CustomMaterialOutputType.CMOT_FLOAT3)
    MEL.connect_material_property(c, "", MP.MP_EMISSIVE_COLOR)
    return _done(m)


def m_demo_rock():
    m = _new(MAT + "/M_OT_DemoRock"); wp = _x(m, E.MaterialExpressionWorldPosition, -1200, 0)
    n = _x(m, E.MaterialExpressionNoise, -900, 0, scale=0.01, levels=4, output_min=0.0, output_max=1.0)
    MEL.connect_material_expressions(wp, "", n, "Position")
    c = _custom(m, "return lerp(float3(0.36, 0.31, 0.24), float3(0.52, 0.46, 0.36), N);", [("N", (n, ""))], E.CustomMaterialOutputType.CMOT_FLOAT3)
    MEL.connect_material_property(c, "", MP.MP_BASE_COLOR); MEL.connect_material_property(_c(m, 0.8, -500, 200), "", MP.MP_ROUGHNESS)
    return _done(m)


def build_materials():
    _mpc()
    return [x.get_name() for x in (m_water(), m_wake(), m_spill(), m_churn(), m_rim(), m_mask(), m_demo_rock())]


def water_mid(parent_actor_comp, **params):
    """material instance of M_OT_Water on a component, with parameter overrides (FlowDir=(x,y), EdgeFoamWidth=..)"""
    mi = parent_actor_comp.create_dynamic_material_instance(0, EAL.load_asset(MAT + "/M_OT_Water"))
    for k, v in params.items():
        if isinstance(v, (tuple, list)): mi.set_vector_parameter_value(k, E.LinearColor(*(list(v) + [0, 0, 0, 0])[:4]))
        else: mi.set_scalar_parameter_value(k, float(v))
    return mi


# ---------------------------------------------------------------- wake ribbons
RIBBON_COLS = 16                                # columns across: wide ribbons with 2 verts per section bent every iso-line at the quad diagonals (zigzag arms)


def _write_obj(path, pts, water_z, width, cols=None):
    """ribbon along pts [(t, x, y)] at water_z (a number, or a function (x, y) -> z for stepped pools), cols+1 verts per point,
    UV0 = (pass time, across 0..1)"""
    C = cols or RIBBON_COLS
    zf = water_z if callable(water_z) else (lambda x, y: water_z)
    L = []
    for i, (t, x, y) in enumerate(pts):
        j0, j1 = max(i - 1, 0), min(i + 1, len(pts) - 1)
        dx, dy = pts[j1][1] - pts[j0][1], pts[j1][2] - pts[j0][2]; n = math.hypot(dx, dy) or 1.0
        nx, ny = -dy / n, dx / n
        tp = max(0.04, min(1.0, i / TAPER_PTS, (len(pts) - 1 - i) / TAPER_PTS)) ** 0.7     # round the ribbon ends, no square cuts
        for k in range(C + 1):
            s_ = k / C - 0.5; vx, vy = x + nx * width * s_ * tp, y + ny * width * s_ * tp
            L.append((vx, vy, t, k / C, zf(vx, vy)))
    R = C + 1
    with open(path, "w") as f:
        f.write("# OpenTide wake ribbon\n")
        for (x, y, _, _, z) in L: f.write(f"v {x:.2f} {-y:.2f} {z:.2f}\n")   # importer keeps cm + Z-up but mirrors Y (OBJ is right-handed)
        for (_, _, t, a, _) in L: f.write(f"vt {t:.5f} {a:.4f}\n")
        f.write("vn 0 0 1\n")
        for i in range(len(pts) - 1):
            for k in range(C):
                a, b = i * R + k + 1, i * R + k + 2; d, c = a + R, b + R
                f.write(f"f {a}/{a}/1 {c}/{c}/1 {d}/{d}/1\nf {a}/{a}/1 {b}/{b}/1 {c}/{c}/1\n")   # winding flipped with the Y mirror


def no_nanite(sm):
    """Every mesh the kit generates for a TRANSLUCENT material must be non-Nanite: Nanite cannot draw translucency, and a
    Nanite mesh with a translucent material silently renders the engine's Default Material in game/MRQ (the editor viewport
    can still look right). Projects that import with 'Build Nanite' on by default hit this on every ribbon/sheet."""
    try:
        ns = sm.get_editor_property("nanite_settings")
        if ns.get_editor_property("enabled"):
            ns.set_editor_property("enabled", False); sm.set_editor_property("nanite_settings", ns); EAL.save_loaded_asset(sm)
        return True
    except Exception as ex:
        print("OpenTide: could not turn Nanite off on", sm.get_path_name(), ex); return False


def wake_from_points(points, water_z_cm, name="OT_Wake", width_cm=900.0, dest=ROOT + "/Generated", spawn=True, hull_cm=None, hull_w_cm=None, angle_deg=19.5):
    """points: [(t_sec, x_cm, y_cm)], resampled to ~40 cm steps. Imports a ribbon mesh and (optionally) places it."""
    pts = [points[0]]
    for p in points[1:]:
        d = math.hypot(p[1] - pts[-1][1], p[2] - pts[-1][2])
        if d >= 40.0: pts.append(p)
    tmp = os.path.join(E.Paths.convert_relative_path_to_full(E.Paths.project_saved_dir()), "OpenTide"); os.makedirs(tmp, exist_ok=True); obj = os.path.join(tmp, name + ".obj")
    _write_obj(obj, pts, (lambda x, y: water_z_cm(x, y) + LIFT_CM) if callable(water_z_cm) else water_z_cm + LIFT_CM, width_cm)
    t = E.AssetImportTask(); t.filename = obj; t.destination_path = dest; t.destination_name = name
    t.automated = True; t.replace_existing = True; t.save = True
    AT.import_asset_tasks([t])
    sm = EAL.load_asset(f"{dest}/{name}")
    if sm: no_nanite(sm)
    if not sm or not spawn: return sm
    EAS = E.get_editor_subsystem(E.EditorActorSubsystem)
    for a in EAS.get_all_level_actors():
        if a.get_actor_label() == name: EAS.destroy_actor(a)
    a = EAS.spawn_actor_from_object(sm, E.Vector(0, 0, 0)); a.set_actor_label(name)
    mat = EAL.load_asset(MAT + "/M_OT_WakeFoam")
    if hull_cm:                                            # per-wake instance: hull transit time + hull width set the stern/arms
        dist = sum(math.hypot(q[1] - p[1], q[2] - p[2]) for p, q in zip(pts, pts[1:])); dt = max(pts[-1][0] - pts[0][0], 1e-3)
        spd = max(dist / dt, 100.0)
        mic = _new(f"{dest}/MI_{name}", E.MaterialInstanceConstant, E.MaterialInstanceConstantFactoryNew())
        MEL.set_material_instance_parent(mic, mat)
        MEL.set_material_instance_scalar_parameter_value(mic, "DebugN", DEBUG_N)
        MEL.set_material_instance_scalar_parameter_value(mic, "Strength", 0.85 if STRENGTH is None else float(STRENGTH))   # reused instances keep old values: always set
        MEL.set_material_instance_scalar_parameter_value(mic, "BowLead", round(0.5 * hull_cm / spd, 4))
        MEL.set_material_instance_scalar_parameter_value(mic, "WakeAngle", float(angle_deg))     # 19.5 Kelvin; fast planing hulls look truer at ~10-12
        MEL.set_material_instance_scalar_parameter_value(mic, "SpeedCmS", round(spd, 1))
        MEL.set_material_instance_scalar_parameter_value(mic, "HalfWidthCm", round(width_cm / 2.0, 1))
        MEL.set_material_instance_scalar_parameter_value(mic, "HullW", round(min(0.6, (hull_w_cm or hull_cm * 0.35) / width_cm), 3))
        EAL.save_loaded_asset(mic); mat = mic
    c = a.static_mesh_component; c.set_material(0, mat)
    c.set_editor_property("cast_shadow", False); c.set_editor_property("receives_decals", False)
    c.set_editor_property("translucency_sort_priority", 10)          # always drawn over the water surface
    c.set_editor_property("render_custom_depth", True); c.set_editor_property("custom_depth_stencil_value", STENCIL)
    return a


def sequence_path(seq, binding, pre_roll_s=0.0):
    """[(t_sec, x, y, z)] for each display frame of a binding's transform track (t = 0 at playback start).
    pre_roll_s > 0 also samples before the start, so a wake is already trailing on frame 0."""
    fr = seq.get_display_rate(); rate = fr.numerator / fr.denominator
    tk = seq.get_tick_resolution(); k = (tk.numerator / tk.denominator) / rate      # channels evaluate in TICKS
    s0, s1 = seq.get_playback_start(), seq.get_playback_end()
    for tr in binding.get_tracks():
        if not isinstance(tr, E.MovieScene3DTransformTrack): continue
        ch = tr.get_sections()[0].get_all_channels()
        curves = [_keys(c, k) for c in ch[:3]]                 # scripting channels have no evaluate(): sample the keys ourselves
        if not all(curves): return None
        return [((f - s0) / rate,) + tuple(_interp(cv, f) for cv in curves) for f in range(s0 - int(pre_roll_s * rate), s1 + 1)]
    return None


def _keys(chan, ticks_per_frame):
    """[(display_frame, value)] sorted, from a scripting double/float channel (default value if it has no keys)"""
    out = []
    for key in chan.get_keys():
        t = key.get_time(E.MovieSceneTimeUnit.DISPLAY_RATE)     # explicit: display frames (the default unit is not ticks)
        n = getattr(t, "frame_number", t); n = getattr(n, "value", n)
        out.append((float(n) + float(getattr(t, "sub_frame", 0.0)), float(key.get_value())))
    if not out and chan.has_default(): out = [(0.0, float(chan.get_default()))]
    return sorted(out)


def _interp(cv, f):
    if f <= cv[0][0]: return cv[0][1]
    if f >= cv[-1][0]: return cv[-1][1]
    lo, hi = 0, len(cv) - 1
    while hi - lo > 1:
        mid = (lo + hi) // 2
        if cv[mid][0] <= f: lo = mid
        else: hi = mid
    (fa, va), (fb, vb) = cv[lo], cv[hi]
    return va + (vb - va) * (f - fa) / max(fb - fa, 1e-6)


def wake_from_sequence(seq_path, actor_label, water_z_cm, name=None, width_cm=900.0, pre_roll_s=0.0):
    """reads the actor's transform track from a Level Sequence and builds its wake ribbon.
    water_z_cm: a number, or a function (x, y) -> z (stepped pools)."""
    seq = EAL.load_asset(seq_path)
    for b in seq.get_bindings():
        if str(b.get_display_name()) != actor_label: continue
        pts = sequence_path(seq, b, pre_roll_s)
        if pts: return wake_from_points([p[:3] for p in pts], water_z_cm, name or ("OT_Wake_" + actor_label), width_cm)
    raise RuntimeError(f"no transform track for {actor_label} in {seq_path}")


def add_time_track(seq, offset_s=0.0):
    """keys MPC_OpenTide.OT_Time = sequence seconds on every frame (linear, deterministic in MRQ)"""
    mpc = _mpc()
    for tr in seq.get_tracks():
        if isinstance(tr, E.MovieSceneMaterialParameterCollectionTrack): seq.remove_track(tr)
    tr = seq.add_track(E.MovieSceneMaterialParameterCollectionTrack); tr.set_editor_property("mpc", mpc)
    s0, s1 = seq.get_playback_start(), seq.get_playback_end(); sec = tr.add_section(); sec.set_range(s0 - 24, s1 + 24)
    fr = seq.get_display_rate(); rate = fr.numerator / fr.denominator
    tick = seq.get_tick_resolution(); k = (tick.numerator / tick.denominator) / rate
    for f in range(s0 - 24, s1 + 25):
        sec.add_scalar_parameter_key("OT_Time", E.FrameNumber(int(round(f * k))), (f - s0) / rate + offset_s)
    return tr


def rim_decal(label, cx, cy, a, b, water_z, half_height=450.0):
    EAS = E.get_editor_subsystem(E.EditorActorSubsystem)
    for x in EAS.get_all_level_actors():
        if x.get_actor_label() == label: EAS.destroy_actor(x)
    d = EAS.spawn_actor_from_class(E.DecalActor, E.Vector(cx, cy, water_z), E.Rotator(0, -90, 0)); d.set_actor_label(label)
    mi = E.MaterialInstanceDynamic  # decals need a constant instance to save with the level
    mic = _new(ROOT + "/Generated/" + f"MI_{label}", E.MaterialInstanceConstant, E.MaterialInstanceConstantFactoryNew())
    mic.set_editor_property("parent", EAL.load_asset(MAT + "/M_OT_RimDecal"))
    E.MaterialEditingLibrary.set_material_instance_vector_parameter_value(mic, "PoolXYAB", E.LinearColor(cx, cy, a, b))
    E.MaterialEditingLibrary.set_material_instance_scalar_parameter_value(mic, "WaterZ", water_z); EAL.save_loaded_asset(mic)
    d.decal.set_decal_material(mic); half = max(a, b) + 700.0
    d.decal.set_editor_property("decal_size", E.Vector(half_height, half, half)); d.set_folder_path("OpenTide")
    return d


# ---------------------------------------------------------------- test map
def build_test_map(map_path=ROOT + "/Maps/OT_TestPool", secs=6.0):
    """one-pool-plus-terrace test: upper pool spills through a notch, 3 m fall with churn into a lower pool, a sled pass with a wake"""
    LES = E.get_editor_subsystem(E.LevelEditorSubsystem); EAS = E.get_editor_subsystem(E.EditorActorSubsystem)
    if EAL.does_asset_exist(map_path): LES.load_level(map_path)
    else: LES.new_level(map_path, False)
    for a in list(EAS.get_all_level_actors()):
        if type(a).__name__ in ("WorldDataLayers", "WorldPartitionMiniMap"): continue
        try: EAS.destroy_actor(a)
        except Exception: pass
    res = os.path.join(PLUGIN_DIR, "Resources", "TestMap"); tasks = []
    for n in ("OT_Rock", "OT_Water", "OT_Spill", "OT_Churn", "OT_Sled"):
        t = E.AssetImportTask(); t.filename = os.path.join(res, n + ".fbx"); t.destination_path = ROOT + "/TestMap"
        t.automated = True; t.replace_existing = True; t.save = True
        ui = E.FbxImportUI(); ui.import_materials = False; ui.import_textures = False
        d = ui.static_mesh_import_data; d.combine_meshes = True; d.auto_generate_collision = False; d.transform_vertex_to_absolute = True
        t.options = ui; tasks.append(t)
    AT.import_asset_tasks(tasks)
    for n in ("OT_Water", "OT_Spill", "OT_Churn"):              # translucent surfaces: never Nanite
        no_nanite(EAL.load_asset(f"{ROOT}/TestMap/{n}"))
    mats = {"OT_Rock": "M_OT_DemoRock", "OT_Water": "M_OT_Water", "OT_Spill": "M_OT_Spill", "OT_Churn": "M_OT_Churn", "OT_Sled": "M_OT_DemoRock"}
    acts = {}
    for n, mn in mats.items():
        a = EAS.spawn_actor_from_object(EAL.load_asset(f"{ROOT}/TestMap/{n}"), E.Vector(0, 0, 0)); a.set_actor_label(n); acts[n] = a
        c = a.static_mesh_component
        if n == "OT_Sled": a.root_component.set_mobility(E.ComponentMobility.MOVABLE)   # sequencer can only move movable actors
        for i in range(c.get_num_materials()): c.set_material(i, EAL.load_asset(f"{MAT}/{mn}"))
        if n in ("OT_Water", "OT_Spill", "OT_Churn"):
            c.set_editor_property("receives_decals", False); c.set_editor_property("render_custom_depth", True)
            c.set_editor_property("custom_depth_stencil_value", STENCIL); c.set_editor_property("cast_shadow", False)
    # the upper pool drifts toward the notch (+X): flow foam
    mic = _new(ROOT + "/Generated/" + "MI_OT_Water_Test", E.MaterialInstanceConstant, E.MaterialInstanceConstantFactoryNew())
    mic.set_editor_property("parent", EAL.load_asset(MAT + "/M_OT_Water"))
    MEL.set_material_instance_vector_parameter_value(mic, "FlowDir", E.LinearColor(0.35, 0.0, 0, 0)); EAL.save_loaded_asset(mic)
    acts["OT_Water"].static_mesh_component.set_material(0, mic)
    acts["OT_Sled"].static_mesh_component.set_material(0, _sled_mat())
    # light
    sun = EAS.spawn_actor_from_class(E.DirectionalLight, E.Vector(0, 0, 2000)); sun.set_actor_rotation(E.Rotator(0, -38, 130), False)
    sun.get_component_by_class(E.DirectionalLightComponent).set_intensity(8.0)
    sun.get_component_by_class(E.DirectionalLightComponent).set_editor_property("atmosphere_sun_light", True)
    EAS.spawn_actor_from_class(E.SkyAtmosphere, E.Vector(0, 0, 0))
    sk = EAS.spawn_actor_from_class(E.SkyLight, E.Vector(0, 0, 500)); sk.get_component_by_class(E.SkyLightComponent).set_editor_property("real_time_capture", True)
    EAS.spawn_actor_from_class(E.ExponentialHeightFog, E.Vector(0, 0, 0))
    pp = EAS.spawn_actor_from_class(E.PostProcessVolume, E.Vector(0, 0, 0)); pp.set_editor_property("unbound", True)
    s = pp.get_editor_property("settings")
    for k, v in (("override_auto_exposure_method", True), ("auto_exposure_method", E.AutoExposureMethod.AEM_MANUAL),
                 ("override_auto_exposure_bias", True), ("auto_exposure_bias", 10.0)):
        s.set_editor_property(k, v)
    pp.set_editor_property("settings", s)
    # rim decals: upper pool (-22 m, 0, r 9 m, water 2.65 m), lower pool (3.5 m, 0, r 13 m, water -0.35 m)
    rim_decal("OT_Rim_Upper", -2200, 0, 900, 900, 265); rim_decal("OT_Rim_Lower", 350, 0, 1300, 1300, -35)
    # sled path across the lower pool (an S through the churn), and its wake
    n = int(secs * 24); path = []
    for f in range(n + 1):
        u = f / n; x = -600 + 1700 * u; y = -900 + 1800 * u + 350 * math.sin(u * math.pi * 1.6)
        path.append((f / 24.0, x, y))
    wake_from_points(path, -35.0, "OT_Wake_Sled", 900.0)
    # sequence: sled transform + camera + OT_Time
    seq = _new(ROOT + "/Maps/OT_TestPool_Seq", E.LevelSequence, E.LevelSequenceFactoryNew())
    seq.set_display_rate(E.FrameRate(24, 1)); seq.set_tick_resolution(E.FrameRate(24000, 1)); seq.set_playback_start(0); seq.set_playback_end(n)
    sb = seq.add_possessable(acts["OT_Sled"]); tr = sb.add_track(E.MovieScene3DTransformTrack); sec = tr.add_section(); sec.set_range(0, n); ch = sec.get_all_channels()
    for f in range(0, n + 1, 2):
        _, x, y = path[f]; _, x2, y2 = path[min(f + 1, n)]; yaw = math.degrees(math.atan2(y2 - y, x2 - x))
        for c_, v in zip(ch[:6], (x, y, -35.0 - 18.0, 0.0, 0.0, yaw)): c_.add_key(E.FrameNumber(f), v, 0.0, E.MovieSceneTimeUnit.DISPLAY_RATE)
    cam = EAS.spawn_actor_from_class(E.CineCameraActor, E.Vector(0, 0, 0)); cc = cam.get_cine_camera_component()
    cc.set_editor_property("current_focal_length", 28.0)
    cb = seq.add_possessable(cam); ct = cb.add_track(E.MovieScene3DTransformTrack); cs = ct.add_section(); cs.set_range(0, n); cch = cs.get_all_channels()
    for f, (x, y, z), (tx, ty, tz) in ((0, (-900, -3400, 1500), (-600, -300, 0)), (n, (1500, -3000, 1400), (1200, 200, 0))):
        d = E.Vector(tx - x, ty - y, tz - z); pit = math.degrees(math.atan2(d.z, math.hypot(d.x, d.y))); yaw = math.degrees(math.atan2(d.y, d.x))
        for c_, v in zip(cch[:6], (x, y, z, 0.0, pit, yaw)): c_.add_key(E.FrameNumber(f), v, 0.0, E.MovieSceneTimeUnit.DISPLAY_RATE)
    cut = seq.add_track(E.MovieSceneCameraCutTrack); cus = cut.add_section(); cus.set_range(0, n)
    cus.set_camera_binding_id(seq.get_portable_binding_id(seq, cb) if hasattr(seq, "get_portable_binding_id") else cb.get_binding_id())
    add_time_track(seq); EAL.save_loaded_asset(seq)
    # chase-distance check (~65 m out, 30 m up, pushing to ~40 m)
    far = _new(ROOT + "/Maps/OT_TestPool_Far", E.LevelSequence, E.LevelSequenceFactoryNew())
    far.set_display_rate(E.FrameRate(24, 1)); far.set_tick_resolution(E.FrameRate(24000, 1)); far.set_playback_start(0); far.set_playback_end(n)
    sb2 = far.add_possessable(acts["OT_Sled"]); t2 = sb2.add_track(E.MovieScene3DTransformTrack); s2 = t2.add_section(); s2.set_range(0, n); ch2 = s2.get_all_channels()
    cam2 = EAS.spawn_actor_from_class(E.CineCameraActor, E.Vector(0, 0, 0)); cam2.set_actor_label("OT_FarCam")
    cam2.get_cine_camera_component().set_editor_property("current_focal_length", 35.0)
    cb2 = far.add_possessable(cam2); c2 = cb2.add_track(E.MovieScene3DTransformTrack); cs2 = c2.add_section(); cs2.set_range(0, n); cc2 = cs2.get_all_channels()
    for f in range(0, n + 1, 2):
        _, x, y = path[f]; _, x2, y2 = path[min(f + 1, n)]; yaw = math.degrees(math.atan2(y2 - y, x2 - x))
        for c_, v in zip(ch2[:6], (x, y, -35.0 - 18.0, 0.0, 0.0, yaw)): c_.add_key(E.FrameNumber(f), v, 0.0, E.MovieSceneTimeUnit.DISPLAY_RATE)
        u = f / n; rx, ry, rz = (-2000 + 800 * u, -5500 + 2200 * u, 3000 - 1200 * u)
        cx, cy, cz = x + rx, y + ry, -35.0 + rz; pit = math.degrees(math.atan2(-rz, math.hypot(rx, ry))); cy_ = math.degrees(math.atan2(-ry, -rx))
        for c_, v in zip(cc2[:6], (cx, cy, cz, 0.0, pit, cy_)): c_.add_key(E.FrameNumber(f), v, 0.0, E.MovieSceneTimeUnit.DISPLAY_RATE)
    cut2 = far.add_track(E.MovieSceneCameraCutTrack); cu2 = cut2.add_section(); cu2.set_range(0, n)
    cu2.set_camera_binding_id(far.get_portable_binding_id(far, cb2) if hasattr(far, "get_portable_binding_id") else cb2.get_binding_id())
    add_time_track(far); EAL.save_loaded_asset(far)
    E.EditorLoadingAndSavingUtils.save_map(E.get_editor_subsystem(E.UnrealEditorSubsystem).get_editor_world(), map_path)
    return map_path


def _sled_mat():
    p = ROOT + "/Generated/M_OT_DemoSled"
    m = _new(p); MEL.connect_material_property(_c(m, (0.55, 0.06, 0.04)), "", MP.MP_BASE_COLOR)
    MEL.connect_material_property(_c(m, 0.4, -900, 200), "", MP.MP_ROUGHNESS); return _done(m)
