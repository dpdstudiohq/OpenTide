"""OpenTide shore water look (MIT). Builds, in YOUR project, from YOUR engine install:
- M_OT_SWLook: starts from a copy of the Niagara Fluids plugin's simple water material, then replaces colour, foam, opacity, normals and roughness.
- M_OT_SWFloor, M_OT_SandPlain, M_OT_SeaFar: OpenTide materials.
Then points the shore system's mesh renderers at them. Settings come from SWL_* environment variables; see Docs/SHORE.md.
Run it through opentide.shore.build_look(), not directly."""
import unreal as E, json, os, traceback
from opentide.shore import defaults as _defaults; KITDEF = _defaults.apply()
EAL = E.EditorAssetLibrary; MEL = E.MaterialEditingLibrary; MP = E.MaterialProperty; AT = E.AssetToolsHelpers.get_asset_tools()
SRC = "/NiagaraFluids/Materials/ShallowWater/WaterMaterialSimple"; D = os.environ.get("OT_SHORE_DEST", "/Game/OpenTide/Shore"); SN = os.environ.get("SWL_SYS", "NS_OT_ShoreWater"); SYS = f"{D}/{SN}"
REP = {"kit_defaults": KITDEF}
dv = lambda k, v: os.environ.get("SWL_" + k, v)


def _x(m, cls, x, y, **kw):
    e = MEL.create_material_expression(m, cls, x, y)
    for k, v in kw.items(): e.set_editor_property(k, v)
    return e


def _sp(m, n, v, x, y): return _x(m, E.MaterialExpressionScalarParameter, x, y, parameter_name=n, default_value=float(v))


def _cu(m, code, ins, out, x, y):
    c = _x(m, E.MaterialExpressionCustom, x, y, code=code, output_type=out); cis = []
    for n, _ in ins:
        ci = E.CustomInput(); ci.set_editor_property("input_name", n); cis.append(ci)
    c.set_editor_property("inputs", cis)
    for n, src in ins: MEL.connect_material_expressions(src, "", c, n)
    return c


def find(m, cls, pname=None):
    for o in E.ObjectIterator(cls):
        p = o.get_path_name()
        if not p.startswith(m.get_path_name() + ":") and m.get_name() + ":" not in p: continue
        if pname is None or str(o.get_editor_property("parameter_name")) == pname: return o
    return None


HD = """
float2 o_uv = otUV; float o_e = 1.0 / otRes;
float4 o_s = Texture2DSampleLevel(otT, otTSampler, o_uv, 0);
float o_hxp = Texture2DSampleLevel(otT, otTSampler, o_uv + float2(o_e, 0), 0).r, o_hxm = Texture2DSampleLevel(otT, otTSampler, o_uv - float2(o_e, 0), 0).r;
float o_hyp = Texture2DSampleLevel(otT, otTSampler, o_uv + float2(0, o_e), 0).r, o_hym = Texture2DSampleLevel(otT, otTSampler, o_uv - float2(0, o_e), 0).r;
float2 o_W = otWP.xy * 0.01;
"""


BIC = """
struct OtBic { float4 S(Texture2D o_tx, SamplerState o_sm, float2 o_u, float o_r) {
  float2 o_p = o_u * o_r - 0.5; float2 o_i = floor(o_p); float2 o_f = o_p - o_i; float2 o_g = 1.0 - o_f;
  float2 o_w0 = o_g * o_g * o_g / 6.0; float2 o_w1 = (4.0 - 6.0 * o_f * o_f + 3.0 * o_f * o_f * o_f) / 6.0; float2 o_w3 = o_f * o_f * o_f / 6.0; float2 o_w2 = 1.0 - o_w0 - o_w1 - o_w3;
  float2 o_a = o_w0 + o_w1; float2 o_b = o_w2 + o_w3; float2 o_t0 = (o_i - 0.5 + o_w1 / o_a) / o_r; float2 o_t1 = (o_i + 1.5 + o_w3 / o_b) / o_r;
  return (o_tx.SampleLevel(o_sm, o_t0, 0) * o_a.x + o_tx.SampleLevel(o_sm, float2(o_t1.x, o_t0.y), 0) * o_b.x) * o_a.y
       + (o_tx.SampleLevel(o_sm, float2(o_t0.x, o_t1.y), 0) * o_a.x + o_tx.SampleLevel(o_sm, o_t1, 0) * o_b.x) * o_b.y; } };
OtBic o_bic;
"""


def _bic(code):
    """rewrite the sim-grid samples (height, normal, whitewater) of a shader to bicubic"""
    if dv("BICUBIC", "0") != "1": return code
    import re
    return BIC + re.sub(r"Texture2DSampleLevel\((otT|otN|otWW), (otTSampler|otNSampler|otWWSampler), (o_uv(?: [+-] (?:float2\([^()]*\)|o_wuv))?), 0\)", r"o_bic.S(\1, \2, \3, otRes)", code)


def _faa(code):
    """SWL_FOAMAA=1 (wide shots): foam detail finer than a pixel fades to its mean instead of aliasing into grain/steps, and the foam body gets metre-scale lace. Off = old look"""
    if dv("FOAMAA", "0") != "1": return code
    def after(c, key, new):
        i = c.index(key); j = c.index("\n", i) + 1; return c[:j] + new + c[j:]
    code = after(code, "float o_n3 =", """float o_px = max(length(ddx(o_W)), length(ddy(o_W)));                       // metres per pixel
o_n1 *= smoothstep(2.4, 0.7, o_px * 7.3); o_n2 *= smoothstep(2.4, 0.7, o_px * 23.0); o_n3 *= smoothstep(2.4, 0.7, o_px * 3.1);
""")
    code = after(code, "float o_bC =", """o_bA = lerp(0.5, o_bA, smoothstep(2.4, 0.7, o_px * 9.0)); o_bB = lerp(0.5, o_bB, smoothstep(2.4, 0.7, o_px * 27.0)); o_bC = lerp(0.5, o_bC, smoothstep(2.4, 0.7, o_px * 61.0));
""")
    lw_ = dv("LACEWAVE", ""); v_ = [float(q) for q in lw_.split(",")] if lw_ else None
    wave = "float2 o_Wa = o_W; float2 o_Wb = o_W; float o_zb = 0.0;\n"
    if v_:
        wave = (f"float2 o_rc = o_W - float2({v_[3]}, {v_[4]}); float o_rr2 = length(o_rc);\nfloat o_zb = smoothstep({v_[1]} - 1.0, {v_[1]} + 1.0, o_W.y);\n"
                f"float2 o_Wa = float2(o_W.x, o_W.y - {v_[0]} * otTm); float2 o_Wb = float2(atan2(o_rc.x, -o_rc.y) * 9.0, o_rr2 - {v_[2]} * otTm);\n")
        out = []
        for ln in code.split("\n"):
            if ln.startswith(("float o_n1 =", "float o_n2 =", "float o_n3 =", "float o_bA =", "float o_bB =", "float o_bC =")): ln = ln.replace("o_W.", "o_Wm.")
            out.append(ln)
        code = "\n".join(out); wave += "float2 o_Wm = o_zb > 0.5 ? o_Wb : o_Wa;\n"
    code = code.replace("float o_n1 =", wave + "float o_n1 =", 1)
    e = "return saturate(o_f);"; assert code.count(e) == 1
    return code.replace(e, """float o_lw2[2]; for (int o_lz2 = 0; o_lz2 < 2; o_lz2++) { float2 o_Wl = o_lz2 == 0 ? o_Wa : o_Wb; float o_lw = 0.0; float o_lam = 0.5;
for (int o_li = 0; o_li < 3; o_li++) { float o_ls = (o_li == 0 ? 0.45 : (o_li == 1 ? 1.1 : 2.6));   // ~2.2 / 0.9 / 0.4 m lace, stretched along the shore
  float2 o_lq = float2(o_Wl.x * 0.62 + 0.5 * sin(o_Wl.y * 0.4), o_Wl.y) * o_ls + OT_LDRIFT * otTm * (1.0 + o_li) + o_li * 17.7;
  float2 o_lg = floor(o_lq); float2 o_lf = o_lq - o_lg; o_lf = o_lf * o_lf * (3.0 - 2.0 * o_lf); float o_lv = 0.0;
  for (int o_lk = 0; o_lk < 4; o_lk++) { float2 o_lc = float2(o_lk & 1, o_lk >> 1); float2 o_lz = lerp(1.0 - o_lf, o_lf, o_lc); o_lv += frac(sin(dot(o_lg + o_lc, float2(127.1, 311.7))) * 43758.5453) * o_lz.x * o_lz.y; }
  o_lv = 1.0 - abs(2.0 * o_lv - 1.0);                                        // ridges = lacy strands
  o_lw += o_lam * lerp(0.5, o_lv, smoothstep(2.4, 0.7, o_px * o_ls * 3.1416)); o_lam *= 0.6; }
o_lw2[o_lz2] = o_lw / 0.98; }
float o_lw = lerp(o_lw2[0], o_lw2[1], o_zb);
float o_wide = smoothstep(0.006, 0.02, o_px);                               // only where pixels are coarser than ~0.6-2 cm
o_f = saturate(o_f); o_f = lerp(o_f, max(OT_FILM * o_f, smoothstep(0.12, 0.95, o_f * (0.10 + 1.0 * smoothstep(OT_LACE0, OT_LACE1, o_lw)))), o_wide);
return saturate(o_f);""").replace("OT_FILM", dv("LACEFILM", "0.30")).replace("OT_LACE0", dv("LACE0", "0.44")).replace("OT_LACE1", dv("LACE1", "0.76")).replace("OT_LDRIFT", "float2(0.02, 0.0)" if v_ else "float2(0.05, 0.11)")


MPCP = f"{D}/MPC_OT_Runner"


def mpc():
    if not EAL.does_asset_exist(MPCP):
        c = AT.create_asset("MPC_OT_Runner", D, E.MaterialParameterCollection, E.MaterialParameterCollectionFactoryNew())
        ps = []
        for n, v in (("RunX", 0.0), ("RunY", 0.0), ("RunT", 0.0), ("RunSpeed", 2.6), ("RunDirY", 1.0)):
            q = E.CollectionScalarParameter(); q.set_editor_property("parameter_name", n); q.set_editor_property("default_value", v); ps.append(q)
        c.set_editor_property("scalar_parameters", ps); EAL.save_loaded_asset(c)
    c = EAL.load_asset(MPCP); ps = list(c.get_editor_property("scalar_parameters"))
    if "RunDirX" not in [str(q.get_editor_property("parameter_name")) for q in ps]:
        q = E.CollectionScalarParameter(); q.set_editor_property("parameter_name", "RunDirX"); q.set_editor_property("default_value", 0.0); ps.append(q)
        c.set_editor_property("scalar_parameters", ps); EAL.save_loaded_asset(c)
    return c


def _cp(m, n, x, y):
    return _x(m, E.MaterialExpressionCollectionParameter, x, y, collection=mpc(), parameter_name=n)


WAVESRC = '''\n// 6 crossing wave trains (0.4-3 m, spread +-80 deg): gradient o_g and Hessian (o_hxx, o_hxy, o_hyy); x in metres
float2 o_g = 0.0; float o_hxx = 0.0, o_hxy = 0.0, o_hyy = 0.0;
for (int o_i = 0; o_i < 6; o_i++) {
  float o_L = 3.0 * pow(0.67, o_i); float o_kk = 6.2832 / o_L; float o_om = sqrt(9.81 * o_kk);
  float o_an = otWind + o_i * 2.39996 + 0.25 * sin(o_i * 1.7); float2 o_dd = float2(cos(o_an), sin(o_an));
  float o_A = otAmp * o_L; float o_ph = dot(o_X, o_dd) * o_kk - o_om * otTm * 0.8 + o_i * 1.9;
  float o_c = cos(o_ph), o_s2 = sin(o_ph);
  o_g += o_A * o_kk * o_c * o_dd;
  float o_hh = -o_A * o_kk * o_kk * o_s2; o_hxx += o_hh * o_dd.x * o_dd.x; o_hxy += o_hh * o_dd.x * o_dd.y; o_hyy += o_hh * o_dd.y * o_dd.y; }\n'''


RIPSRC = """

float2 o_rg = 0.0; float o_rnear = 0.0;
{ float2 o_rd = o_W - float2(otRX, otRY) * 0.01; o_rnear = 1.0 - smoothstep(0.6, 1.5, length(o_rd));
  float o_kr = 6.2832 / otRipL; float o_gw = 0.045 * (otRipL / 0.25) * (otRipL / 0.25); float2 o_rb = normalize(float2(otDirX, otDirY) + float2(1e-4, 0.0)); float2 o_rp = float2(-o_rb.y, o_rb.x);
  for (int o_sk = 0; o_sk < 6; o_sk++) { float o_st = (floor(otRT / otStep) - o_sk) * otStep; if (o_st < 0.0) continue; float o_ag = otRT - o_st;
    float2 o_c = o_rp * ((fmod(floor(otRT / otStep) - o_sk, 2.0) < 0.5) ? -0.12 : 0.12) + o_rb * otSpd * o_ag;
    float2 o_v = o_rd - o_c; float o_r = max(length(o_v), 1e-3); float o_R = 0.12 + 0.75 * o_ag; float o_u = o_r - o_R;
    float o_an2 = atan2(o_v.y, o_v.x); float o_brk = lerp(1.0, saturate(0.55 + 0.45 * sin(o_an2 * 3.0 + o_sk * 2.1) + 0.3 * sin(o_an2 * 7.0 - o_sk * 1.3)), otRipBrk);
    float o_A = 0.010 * exp(-o_ag / otRipDec) * exp(-o_u * o_u / o_gw) * o_brk;
    float o_dh = o_A * (-o_kr * sin(o_u * o_kr) - 2.0 * o_u / o_gw * cos(o_u * o_kr));
    o_rg += o_dh * o_v / o_r; }
  float2 o_bv = o_rd + o_rb * 0.22; float o_bh = 0.025 * exp(-dot(o_bv, o_bv) / 0.10); o_rg += o_bh * (-2.0 * o_bv / 0.10);   // bow bulge ahead of the shins
  float o_bk2 = dot(o_rd, o_rb), o_lt = dot(o_rd, o_rp);
  if (o_bk2 > 0.0) { float o_w = abs(o_lt) - 0.18 - o_bk2 * 0.354; float o_vh = 0.008 * exp(-o_bk2 / 2.8) * exp(-o_w * o_w / 0.006);
    o_rg += o_vh * (-2.0 * o_w / 0.006) * sign(o_lt) * o_rp; }
  o_rg *= otRipK; }
"""


def _rip_ins(m, x, y):
    return [("otRX", _cp(m, "RunX", x, y)), ("otRY", _cp(m, "RunY", x, y + 60)), ("otRT", _cp(m, "RunT", x, y + 120)), ("otSpd", _cp(m, "RunSpeed", x, y + 180)),
            ("otDirX", _cp(m, "RunDirX", x, y + 240)), ("otDirY", _cp(m, "RunDirY", x, y + 300)), ("otStep", _sp(m, "OT_StepS2", dv("STEPS", "0.36"), x, y + 360)),
            ("otRipK", _sp(m, "OT_RipK", dv("RIPK", "0"), x, y + 420)), ("otRipL", _sp(m, "OT_RipLenM", dv("RIPL", "0.25"), x, y + 480)),
            ("otChopNear", _sp(m, "OT_ChopNear", dv("CHOPNEAR", "1.0"), x, y + 540)), ("otRipDec", _sp(m, "OT_RipDecay", dv("RIPDEC", "0.7"), x, y + 600)),
            ("otRipBrk", _sp(m, "OT_RipBreak", dv("RIPBRK", "0"), x, y + 660))]


def look():
    p = f"{D}/M_OT_SWLook"
    if EAL.does_asset_exist(p): EAL.delete_asset(p)
    m = EAL.duplicate_asset(SRC, p)
    T = find(m, E.MaterialExpressionTextureObjectParameter, "Tex"); NT = find(m, E.MaterialExpressionTextureObjectParameter, "NormalTex")
    WT = find(m, E.MaterialExpressionTextureObjectParameter, "WhitewaterTex"); UV = find(m, E.MaterialExpressionTextureCoordinate)
    REP["found"] = [str(bool(x)) for x in (T, NT, WT, UV)]
    wp = _x(m, E.MaterialExpressionWorldPosition, -2200, 900); tm = _x(m, E.MaterialExpressionTime, -2200, 980)
    base = [("otUV", UV), ("otT", T), ("otWP", wp), ("otTm", tm), ("otRes", _sp(m, "OT_SimRes", dv("RES", "128"), -2200, 1060))]
    pdS = _x(m, E.MaterialExpressionPixelDepth, -2200, 1120)
    foam = _cu(m, _faa(_bic(HD + """
float4 o_n = Texture2DSampleLevel(otN, otNSampler, o_uv, 0);
float o_steep = 1.0 - saturate(abs(o_n.z));
float o_ww = Texture2DSampleLevel(otWW, otWWSampler, o_uv, 0).r * otWWk;
float o_d = o_s.r;
float o_shore = smoothstep(otShore, 0.0, o_d) * step(0.05, o_d);
float o_n1 = sin(o_W.x * 7.3 + sin(o_W.y * 5.1 + otTm * 0.7) * 2.0) * sin(o_W.y * 6.7 + sin(o_W.x * 4.3 - otTm * 0.6) * 2.0);
float o_n2 = sin(o_W.x * 23.0 + 3.0 * sin(o_W.y * 17.0 + otTm)) * sin(o_W.y * 21.0 + 3.0 * sin(o_W.x * 13.0 - otTm));
float o_n3 = sin(o_W.x * 3.1 + 2.0 * sin(o_W.y * 2.3 - otTm * 0.4)) * sin(o_W.y * 2.9 + 2.0 * sin(o_W.x * 1.7 + otTm * 0.3));
float o_brk = saturate(0.35 + 0.35 * o_n1 + 0.35 * o_n2 + 0.3 * o_n3);

float2 o_dv = (otWP.xy - float2(otRX, otRY)) * 0.01;            // metres from runner
float o_r = length(o_dv);
float o_bA = saturate(0.5 + 0.5 * sin(o_W.x * 9.0 + 2.5 * sin(o_W.y * 7.0 + otTm * 2.1)) * sin(o_W.y * 8.3 + 2.5 * sin(o_W.x * 6.1 - otTm * 1.7)));
float o_bB = saturate(0.5 + 0.5 * sin(o_W.x * 27.0 + 3.0 * sin(o_W.y * 19.0 - otTm * 3.0)) * sin(o_W.y * 25.0 + 3.0 * sin(o_W.x * 17.0 + otTm * 2.6)));
float o_bC = saturate(0.5 + 0.5 * sin(o_W.x * 61.0 + 4.0 * sin(o_W.y * 53.0 + otTm * 5.0)) * sin(o_W.y * 57.0 + 4.0 * sin(o_W.x * 47.0 - otTm * 4.4)));
float o_patch = saturate(o_bA * 0.55 + o_bB * 0.3 + o_bC * 0.25);
float o_halo = smoothstep(otHaloR, 0.25, o_r + 0.35 * (o_bA - 0.5)) * smoothstep(0.25, 0.75, o_patch);
float2 o_bk = normalize(float2(otDirX, otDirY) + float2(1e-4, 0.0));   // unit vector pointing behind the runner
float o_lat = dot(o_dv, float2(-o_bk.y, o_bk.x));
float o_back = dot(o_dv, o_bk);                                 // metres behind the runner
float o_age = o_back / max(otSpd, 0.1);                         // seconds since he was here
float o_trail = step(0.0, o_back) * exp(-o_age / otDecay) * smoothstep(0.9 + 0.12 * o_back, 0.15, abs(o_lat)) * smoothstep(0.45, 0.85, o_bC * 0.6 + o_bB * 0.4) * 0.55;
float o_ring = 0.0;                                              // per-footstep splash rings
for (int o_k = 0; o_k < 5; o_k++) { float o_tk = (floor(otRT / otStep) - o_k) * otStep; float o_a = otRT - o_tk; if (o_tk < 0.0) continue;
  float2 o_fp = float2(-o_bk.y, o_bk.x) * ((fmod(floor(otRT / otStep) - o_k, 2.0) < 0.5) ? -0.12 : 0.12) + o_bk * otSpd * o_a;
  float o_rr = length(o_dv - o_fp); float o_rad = 0.15 + 0.9 * o_a;
  o_ring = max(o_ring, exp(-o_a / 0.7) * smoothstep(0.09, 0.0, abs(o_rr - o_rad)) * (0.4 + 0.6 * o_bB)); }

float o_vk = step(0.0, o_back) * exp(-o_back / 2.8) * smoothstep(0.10 + 0.03 * o_back, 0.0, abs(abs(o_lat) - 0.18 - o_back * 0.354)) * smoothstep(0.3, 0.7, o_bB * 0.5 + o_bA * 0.5);
o_ring = max(o_ring, o_vk * 0.9 * otVk); o_trail *= otVk;
float o_brkf = smoothstep(otF0, otF1, o_steep) * o_brk;          // only true breaking crests
float o_f = max(max(max(o_halo, o_trail), o_ring * 0.8), max(max(o_brkf, o_ww * o_brk), o_shore * 0.85 * o_brk));

// surface slope + crest curvature (water piling against rocks/legs, wave fronts), broken into lace. Runner-procedural foam optional.
if (otSimF > 0.5) {
  float o_cell = otGridCm / otRes;                                                   // cm per sim texel
  float o_h0 = o_s.r;
  float o_slp = length(float2(o_hxp - o_hxm, o_hyp - o_hym)) / (2.0 * o_cell);        // dh/dx (unitless)
  float o_lap = (o_hxp + o_hxm + o_hyp + o_hym - 4.0 * o_h0) / (o_cell * o_cell) * 1e4; // crest curvature (1/m)
  float o_edge = smoothstep(otEdgeCm, 0.0, o_d) * step(0.02, o_d);                   // thin band at the waterline
  if (otSWarp > 0.0) {
    float o_k = 6.2831853 / max(otSWave, 0.5);
    float o_mw = sin(o_W.x * o_k + 1.7 * sin(o_W.x * o_k * 0.43 + otTm * 0.11) + otTm * 0.07) + 0.45 * sin(o_W.x * o_k * 2.3 - otTm * 0.13 + 0.8 * sin(o_W.y * 1.1));
    float2 o_wuv = float2(0.0, otSWarp * o_mw) / max(otGridM, 1.0);                     // meander across the shore, long along it
    float o_dw = Texture2DSampleLevel(otT, otTSampler, o_uv + o_wuv, 0).r;   // same channel as o_d
    float o_tooth = 0.5 + 0.5 * sin(o_W.x * 6.2831853 / 0.55 + 2.2 * sin(o_W.x * 1.3 + otTm * 0.2));   // ~0.55 m rounded fingers
    float o_tw = otEdgeCm * (1.0 + otComb * (o_tooth * o_tooth * 1.6 - 0.5));
    o_edge = max(o_edge * 0.35, smoothstep(o_tw * 1.6, 0.0, o_dw) * step(0.02, o_dw));
  }
  float o_pile = saturate(o_slp * otSlpK) + saturate(-o_lap * otLapK);               // piling / fronts
  float o_lacN = saturate(0.5 + 0.5 * o_n2) * 0.6 + saturate(0.5 + 0.5 * o_n1) * 0.4;
  float o_lace = smoothstep(0.42, 0.72, o_lacN + 0.25 * o_pile);
  float o_sf = saturate(o_edge * (0.55 + o_pile) + o_pile * smoothstep(otEdgeCm * 6.0, 0.0, o_d) * 0.8) * o_lace;
  float o_bub = saturate(o_bB * 0.45 + o_bC * 0.55);                                  // fine bubbles: foam breaks into speckles at its edges
  o_sf *= lerp(1.0, smoothstep(0.62 - 0.5 * o_sf, 0.78 - 0.4 * o_sf, o_bub), saturate(otBub));
  o_f = max(o_f * otRunF, max(o_sf, o_ww * o_brk));
}
o_f = max(o_f, otDbg * step(length(o_W - float2(otDbgX, otDbgY)), 3.0));   // debug: forced foam disc (3 m) at a fixed world point
o_f = max(o_f, otDbg * step(o_r, 1.0));                                        // debug: forced foam disc (1 m) at the MPC runner position
if (otDbg > 1.5) { for (int o_mk = -1; o_mk <= 6; o_mk++) o_f = max(o_f, step(length(o_W - float2(o_mk * 2.0, 1.5)), 0.25)); }   // debug 2: 0.25 m markers every 2 m on the run line y=1.5
return saturate(o_f);""")), base + [("otN", NT), ("otDbg", _sp(m, "OT_FoamDbg", dv("FOAMDBG", "0"), -1800, 2280)), ("otDbgX", _sp(m, "OT_FoamDbgX", dv("FOAMDBGX", "0"), -1800, 2340)), ("otDbgY", _sp(m, "OT_FoamDbgY", dv("FOAMDBGY", "0"), -1800, 2400)), ("otWW", WT), ("otWWk", _sp(m, "OT_Whitewater", dv("WW", "0.6"), -1800, 1140)),
                                   ("otShore", _sp(m, "OT_ShoreFoamCm", dv("SHORE", "4.0"), -1800, 1200)), ("otSimF", _sp(m, "OT_SimFoam", dv("SIMFOAM", "0"), -1800, 2400)), ("otRunF", _sp(m, "OT_RunnerFoam", dv("RUNNERFOAM", "1"), -1800, 2460)),
                                   ("otGridCm", _sp(m, "OT_GridCm", dv("GRIDCM", "2000"), -1800, 2520)), ("otEdgeCm", _sp(m, "OT_EdgeFoamCm", dv("EDGECM", "3.0"), -1800, 2580)),
                                   ("otSlpK", _sp(m, "OT_FoamSlopeK", dv("SLPK", "6.0"), -1800, 2640)), ("otLapK", _sp(m, "OT_FoamLapK", dv("LAPK", "0.8"), -1800, 2700)), ("otBub", _sp(m, "OT_FoamBubble", dv("BUB", "0"), -1800, 2760)), ("otSWarp", _sp(m, "OT_FoamSWarpM", dv("SWARP", "0"), -1800, 2820)), ("otSWave", _sp(m, "OT_FoamSWaveM", dv("SWAVE", "6.0"), -1800, 2880)), ("otComb", _sp(m, "OT_FoamComb", dv("COMB", "0"), -1800, 2940)), ("otGridM", _sp(m, "OT_GridM", dv("GRIDM", "100"), -1800, 3000)),
                                   ("otF0", _sp(m, "OT_FoamSteep0", dv("F0", "0.22"), -1800, 1260)), ("otF1", _sp(m, "OT_FoamSteep1", dv("F1", "0.5"), -1800, 1320)),
                                   ("otRX", _cp(m, "RunX", -2000, 1500)), ("otRY", _cp(m, "RunY", -2000, 1560)), ("otRT", _cp(m, "RunT", -2000, 1620)),
                                   ("otSpd", _cp(m, "RunSpeed", -2000, 1680)), ("otDirY", _cp(m, "RunDirY", -2000, 1740)), ("otDirX", _cp(m, "RunDirX", -2000, 1800)),
                                   ("otHaloR", _sp(m, "OT_HaloM", dv("HALOM", "1.6"), -1800, 1800)), ("otDecay", _sp(m, "OT_FoamDecayS", dv("DECAY", "1.2"), -1800, 1860)),
                                   ("otStep", _sp(m, "OT_StepS", dv("STEPS", "0.36"), -1800, 1920)), ("otVk", _sp(m, "OT_WakeK", dv("WAKEK", "1.0"), -1800, 2460))],
               E.CustomMaterialOutputType.CMOT_FLOAT1, -1200, 900)
    fc = json.loads(dv("FOAMC", "[0.62, 0.80, 0.72]"))
    bc = _cu(m, "return otFC * otF;", [("otFC", _x(m, E.MaterialExpressionConstant3Vector, -900, 820, constant=E.LinearColor(*fc, 1))), ("otF", foam)], E.CustomMaterialOutputType.CMOT_FLOAT3, -700, 820)
    MEL.connect_material_property(bc, "", MP.MP_BASE_COLOR)
    op = _cu(m, "return saturate(otF * " + dv("FOAMOP", "0.75") + ");", [("otF", foam)], E.CustomMaterialOutputType.CMOT_FLOAT1, -700, 900)
    MEL.connect_material_property(op, "", MP.MP_OPACITY)
    nrm = _cu(m, HD + """
float4 o_n = Texture2DSampleLevel(otN, otNSampler, o_uv, 0);
float2 o_X = o_W;
// 6 crossing wave trains (0.4-3 m, spread +-80 deg): gradient o_g and Hessian (o_hxx, o_hxy, o_hyy); x in metres
float2 o_g = 0.0; float o_hxx = 0.0, o_hxy = 0.0, o_hyy = 0.0;
for (int o_i = 0; o_i < 6; o_i++) {
  float o_L = 3.0 * pow(0.67, o_i); float o_kk = 6.2832 / o_L; float o_om = sqrt(9.81 * o_kk);
  float o_an = otWind + o_i * 2.39996 + 0.25 * sin(o_i * 1.7); float2 o_dd = float2(cos(o_an), sin(o_an));
  float o_A = otAmp * o_L; float o_ph = dot(o_X, o_dd) * o_kk - o_om * otTm * 0.8 + o_i * 1.9;
  float o_c = cos(o_ph), o_s2 = sin(o_ph);
  o_g += o_A * o_kk * o_c * o_dd;
  float o_hh = -o_A * o_kk * o_kk * o_s2; o_hxx += o_hh * o_dd.x * o_dd.x; o_hxy += o_hh * o_dd.x * o_dd.y; o_hyy += o_hh * o_dd.y * o_dd.y; }
float3 o_b = (dot(o_n.xyz, o_n.xyz) > 0.01) ? normalize(o_n.xyz) : float3(0, 0, 1);
o_g *= saturate(1.0 - otPD / otNF);
""" + RIPSRC + """
o_g *= lerp(1.0, otChopNear, o_rnear);
return normalize(float3(o_b.xy - o_g * otChop * 12.5 - o_rg * otRipN, o_b.z));""", base + _rip_ins(m, -2600, 1500) + [("otRipN", _sp(m, "OT_RipNormal", dv("RIPN", "1.0"), -1800, 2520)), ("otN", NT), ("otPD", pdS), ("otNF", _sp(m, "OT_NormFar", dv("NORMFAR", "1e9"), -1800, 2040)), ("otChop", _sp(m, "OT_Chop", dv("CHOP", "0.08"), -1800, 1380)), ("otWind", _sp(m, "OT_WindRad", dv("WIND", "1.2"), -1800, 1980)), ("otAmp", _sp(m, "OT_WaveAmp", dv("AMP", "0.010"), -1800, 2040))], E.CustomMaterialOutputType.CMOT_FLOAT3, -1200, 600)
    MEL.connect_material_property(nrm, "", MP.MP_NORMAL)
    stk = _cu(m, HD + """float2 o_X = o_W;""" + WAVESRC + """float2 o_al = float2(cos(otWind), sin(otWind)); float2 o_ac = float2(-o_al.y, o_al.x);
float o_u = dot(o_W, o_al), o_v = dot(o_W, o_ac);
float o_st = pow(saturate(0.5 + 0.5 * sin(o_v * 2.6 + 1.8 * sin(o_u * 0.35 + otTm * 0.25) + 55.0 * dot(o_g, o_ac))), 5.0);
float o_st2 = pow(saturate(0.5 + 0.5 * sin(o_v * 6.1 + 1.2 * sin(o_u * 0.6 - otTm * 0.31) + 35.0 * dot(o_g, o_al))), 7.0);
return float3(0.80, 0.88, 0.90) * (o_st * 0.7 + o_st2 * 0.4) * otStk;""", base + [("otWind", _sp(m, "OT_WindRad3", dv("WIND", "1.2"), -1800, 2100)), ("otAmp", _sp(m, "OT_WaveAmp3", dv("AMP", "0.010"), -1800, 2160)),
              ("otStk", _sp(m, "OT_Streak", dv("STREAK", "0.10"), -1800, 2220))], E.CustomMaterialOutputType.CMOT_FLOAT3, -700, 1200)
    MEL.connect_material_property(stk, "", MP.MP_EMISSIVE_COLOR)
    rough = _cu(m, "return lerp(0.02, 0.75, saturate(otF * 1.5));", [("otF", foam)], E.CustomMaterialOutputType.CMOT_FLOAT1, -700, 980)
    MEL.connect_material_property(rough, "", MP.MP_ROUGHNESS)
    msk = _cu(m, """float4 o_s = Texture2DSampleLevel(otT, otTSampler, otUV, 0); float o_m = (o_s.g > otMin || o_s.r > 1e-5) ? 1.0 : 0.0;
float o_e = max(abs(otWP.x), abs(otWP.y)); float o_hd = frac(sin(dot(floor(otWP.xy * 0.5), float2(12.9898, 78.233))) * 43758.5453);
if (otEF > 0.0) o_m *= (o_hd < saturate((otEH + otEF - o_e) / otEF)) ? 1.0 : 0.0;
return o_m;""",
              [("otT", T), ("otUV", UV), ("otWP", wp), ("otMin", _sp(m, "OT_MaskDepthMin", dv("MASKMIN", "0.3"), -1800, 1440)),
               ("otEH", _sp(m, "OT_EdgeH", dv("EDGEH", "4000"), -1800, 1500)), ("otEF", _sp(m, "OT_EdgeF", dv("EDGEF", "0"), -1800, 1560))], E.CustomMaterialOutputType.CMOT_FLOAT1, -700, 1060)
    MEL.connect_material_property(msk, "", MP.MP_OPACITY_MASK)
    for o in E.ObjectIterator(E.MaterialExpressionVectorParameter):
        if "M_OT_SWLook" not in o.get_path_name(): continue
        n = str(o.get_editor_property("parameter_name"))
        if n == "Absorption": o.set_editor_property("default_value", E.LinearColor(*json.loads(dv("ABS", "[0.0050, 0.0012, 0.0017]")), 0))
        if n == "Scatterieng": o.set_editor_property("default_value", E.LinearColor(*json.loads(dv("SCAT", "[0.00004, 0.00022, 0.00030]")), 0))
    REP["slw"] = "off"
    if float(dv("FACETK", "0")) > 0.0 or float(dv("FACETG", "0")) > 0.0:
        try:
            slw = find(m, E.MaterialExpressionSingleLayerWaterMaterialOutput)
            names = [str(n) for n in MEL.get_material_expression_input_names(slw)]; ins = MEL.get_inputs_for_material_expression(m, slw)
            REP["slw"] = {"names": names, "ins": [i.get_class().get_name() if i else None for i in ins]}
            REP["refraction_in"] = str(MEL.get_material_property_input_node(m, MP.MP_REFRACTION))[:120]
            def _in(nm):
                for n_, i_ in zip(names, ins):
                    if nm.lower() in n_.lower(): return n_, i_
                return None, None
            cv = _x(m, E.MaterialExpressionCameraVectorWS, -900, 1500)
            fk = _sp(m, "OT_FacetAbsK", dv("FACETK", "0"), -900, 1560); fg = _sp(m, "OT_FacetScatK", dv("FACETG", "0"), -900, 1620)
            an, ai = _in("Absorption"); sn, si = _in("Scattering")
            if ai:
                fa = _cu(m, """float3 o_n = normalize(otN); float o_sl = length(o_n.xy) / max(o_n.z, 0.25);
float o_g = 1.0 - saturate(dot(o_n, normalize(otV)));
return otA * (1.0 + otK * o_sl) * lerp(1.0, 0.55, saturate(o_g * otG * 0.5));""", [("otN", nrm), ("otV", cv), ("otA", ai), ("otK", fk), ("otG", fg)], E.CustomMaterialOutputType.CMOT_FLOAT3, -500, 1500)
                MEL.connect_material_expressions(fa, "", slw, an)
            if si:
                fs = _cu(m, """float3 o_n = normalize(otN); float o_g = 1.0 - saturate(dot(o_n, normalize(otV)));
float o_sl = length(o_n.xy) / max(o_n.z, 0.25);
return otS * (1.0 + otG * (3.0 * o_g * o_g + 2.0 * o_sl));""", [("otN", nrm), ("otV", cv), ("otS", si), ("otG", fg)], E.CustomMaterialOutputType.CMOT_FLOAT3, -500, 1600)
                MEL.connect_material_expressions(fs, "", slw, sn)
            REP["slw_wired"] = [an, sn]
        except Exception as e_: REP["slw"] = "ERR " + repr(e_)[:300]
    MEL.recompile_material(m); EAL.save_loaded_asset(m); return p


def floor():
    p = f"{D}/M_OT_SWFloor"
    if EAL.does_asset_exist(p): EAL.delete_asset(p)
    m = AT.create_asset("M_OT_SWFloor", D, E.Material, E.MaterialFactoryNew())
    m.set_editor_property("blend_mode", E.BlendMode.BLEND_MASKED); m.set_editor_property("used_with_niagara_mesh_particles", True)
    T = _x(m, E.MaterialExpressionTextureObjectParameter, -2200, 100, parameter_name="Tex"); UV = _x(m, E.MaterialExpressionTextureCoordinate, -2200, 0)
    wp = _x(m, E.MaterialExpressionWorldPosition, -2200, 200); tm = _x(m, E.MaterialExpressionTime, -2200, 280)
    base = [("otUV", UV), ("otT", T), ("otWP", wp), ("otTm", tm), ("otRes", _sp(m, "OT_SimRes", dv("RES", "128"), -2200, 360))]
    col = _cu(m, HD + """
float o_gr = sin(o_W.x * 41.0 + 3.0 * sin(o_W.y * 29.0)) * sin(o_W.y * 37.0 + 3.0 * sin(o_W.x * 31.0));
float o_big = sin(o_W.x * 1.3 + sin(o_W.y * 0.9) * 1.5) * 0.5 + 0.5;
float o_rip = sin(o_W.y * 9.0 + 1.5 * sin(o_W.x * 2.1)) * 0.5 + 0.5;
return float3(0.74, 0.64, 0.46) * (0.84 + 0.07 * o_gr + 0.06 * o_big + 0.05 * o_rip);""", base, E.CustomMaterialOutputType.CMOT_FLOAT3, -1200, 0)
    MEL.connect_material_property(col, "", MP.MP_BASE_COLOR)
    cau = _cu(m, HD + """
float2 o_q = o_W * 2.6; float o_t = otTm * 0.6; float o_c = 0.0;
for (int o_k = 0; o_k < 3; o_k++) { float2 o_r = o_q * (1.0 + o_k * 0.73) + float2(o_t * (0.7 + 0.2 * o_k), -o_t * (0.5 + 0.13 * o_k));
  float o_a = abs(sin(o_r.x + 1.6 * sin(o_r.y * 1.21 + o_t))) * abs(sin(o_r.y + 1.6 * sin(o_r.x * 0.87 - o_t)));
  o_c += pow(saturate(1.0 - o_a), 7.0) / (1.0 + o_k * 0.6); }
float o_lap = (o_hxp + o_hxm + o_hyp + o_hym - 4.0 * o_s.r);
float o_sim = saturate(1.0 - o_lap * otCauSim);
float o_deep = saturate(o_s.r / 6.0);
return float3(1.0, 0.97, 0.86) * o_c * otCauK * o_sim * o_deep;""", base + [("otCauK", _sp(m, "OT_CausticK", dv("CAUK", "0.9"), -1800, 440)), ("otCauSim", _sp(m, "OT_CausticSim", dv("CAUSIM", "0.4"), -1800, 500))],
              E.CustomMaterialOutputType.CMOT_FLOAT3, -1200, 250)
    em = _cu(m, "return otCl * otCa;", [("otCl", col), ("otCa", cau)], E.CustomMaterialOutputType.CMOT_FLOAT3, -700, 250)
    MEL.connect_material_property(em, "", MP.MP_EMISSIVE_COLOR)
    msk = _cu(m, "return Texture2DSampleLevel(otT, otTSampler, otUV, 0).r > 0.05 ? 1.0 : 0.0;", [("otT", T), ("otUV", UV)], E.CustomMaterialOutputType.CMOT_FLOAT1, -700, 400)
    MEL.connect_material_property(msk, "", MP.MP_OPACITY_MASK)
    MEL.connect_material_property(_x(m, E.MaterialExpressionConstant, -700, 480, r=0.85), "", MP.MP_ROUGHNESS)
    MEL.recompile_material(m); EAL.save_loaded_asset(m); return p


SWS = '''float o_sw = otSurf + otSwA * (0.55 * sin(otTm * 0.85 + o_X.x * 0.04) + 0.3 * sin(otTm * 1.37 - o_X.x * 0.09 + 1.3) + 0.15 * sin(otTm * 2.3 + o_X.x * 0.21));
float o_hz = otWP.z - o_sw;                                         // cm above the swash line
float o_wet = 1.0 - smoothstep(0.0, otWetCm, o_hz - 1.0);          // wet band above the water edge
float o_fn = saturate(0.5 + 0.5 * sin(o_X.x * 5.3 + 2.0 * sin(o_X.y * 3.1 + otTm)) * sin(o_X.y * 4.1 + 2.0 * sin(o_X.x * 2.7 - otTm * 1.3)));
float o_fw = lerp(1.0, 0.3 + 1.9 * saturate(0.5 + 0.5 * sin(o_X.x * 1.3 + 2.0 * sin(o_X.x * 0.37 + otTm * 0.2))), saturate(otLace));
float o_foam = smoothstep(2.2 * o_fw, 0.2, abs(o_hz + 0.6 * o_fw)) * smoothstep(0.25 + 0.2 * saturate(otLace), 0.65, o_fn);   // broken foam line at the moving edge
'''


def sand_tex():
    out = {}
    for k, f, nrm in (("D", "damp_beach_sand_02_diff_2k.jpg", False), ("N", "damp_beach_sand_02_nor_gl_2k.jpg", True)):
        dst = f"{D}/Tex"; nm = "T_OT_Sand_" + k; ap = f"{dst}/{nm}"
        if not EAL.does_asset_exist(ap):
            t = E.AssetImportTask(); t.set_editor_property("filename", os.path.join(os.environ["OT_SHORE_RES"], f))
            t.set_editor_property("destination_path", dst); t.set_editor_property("destination_name", nm)
            t.set_editor_property("automated", True); t.set_editor_property("save", True); t.set_editor_property("replace_existing", True)
            AT.import_asset_tasks([t])
        tx = EAL.load_asset(ap)
        if nrm and tx:
            tx.set_editor_property("compression_settings", E.TextureCompressionSettings.TC_NORMALMAP); tx.set_editor_property("srgb", False); EAL.save_loaded_asset(tx)
        out[k] = tx
    return out


def _sand_deep():
    v = dv("SANDDEEP", "")
    if not v: return ""
    z0, z1, r, g, b = [float(x) for x in v.split(",")]
    return f"o_c3 = lerp(o_c3, float3({r}, {g}, {b}), smoothstep({-z0}, {-z1}, -otWP.z)); "


def sandplain():
    p = f"{D}/M_OT_SandPlain"
    if EAL.does_asset_exist(p): EAL.delete_asset(p)
    tx = sand_tex()
    m = AT.create_asset("M_OT_SandPlain", D, E.Material, E.MaterialFactoryNew())
    wp = _x(m, E.MaterialExpressionWorldPosition, -1400, 0); tm = _x(m, E.MaterialExpressionTime, -1400, 80)
    TD = _x(m, E.MaterialExpressionTextureObject, -1400, 160, texture=tx["D"]); TN = _x(m, E.MaterialExpressionTextureObject, -1400, 240, texture=tx["N"])
    P = lambda n, v, y: _sp(m, n, dv(n.replace("OT_", "").upper(), v), -1400, y)
    common = [("otWP", wp), ("otTm", tm), ("otSurf", P("OT_SurfZ", "0", 320)), ("otRefr", P("OT_Refract", "0.8", 380)), ("otWind", P("OT_WindRad", "1.2", 440)),
              ("otAmp", P("OT_WaveAmp", "0.010", 500)), ("otS1", P("OT_SandTile1", "2.2", 560)), ("otS2", P("OT_SandTile2", "5.3", 620)),
              ("otSwA", P("OT_SwashCm", "3.0", 1400)), ("otWetCm", P("OT_WetCm", "14", 1460)), ("otLace", P("OT_Lace", "0", 1520)), ("otBars", P("OT_Bars", "0", 1940)), ("otKg", P("OT_SandGain", "0.95", 1580)),
              ("otKh", _x(m, E.MaterialExpressionConstant3Vector, -1400, 1640, constant=E.LinearColor(*json.loads(dv("SANDKH", "[0.70, 0.66, 0.48]")), 1))),
              ("otCPD", _x(m, E.MaterialExpressionPixelDepth, -1400, 1700)), ("otCF", P("OT_CauFar", "1e9", 1760)), ("otCalm", P("OT_Calm", "0", 1820))]
    PRE = """float2 o_X = otWP.xy * 0.01; float o_D = max(0.0, (otSurf - otWP.z) * 0.01);
""" + """// 6 crossing wave trains (0.4-3 m, spread +-80 deg): gradient o_g and Hessian (o_hxx, o_hxy, o_hyy); x in metres
float2 o_g = 0.0; float o_hxx = 0.0, o_hxy = 0.0, o_hyy = 0.0;
for (int o_i = 0; o_i < 6; o_i++) {
  float o_L = 3.0 * pow(0.67, o_i); float o_kk = 6.2832 / o_L; float o_om = sqrt(9.81 * o_kk);
  float o_an = otWind + o_i * 2.39996 + 0.25 * sin(o_i * 1.7); float2 o_dd = float2(cos(o_an), sin(o_an));
  float o_A = otAmp * o_L; float o_ph = dot(o_X, o_dd) * o_kk - o_om * otTm * 0.8 + o_i * 1.9;
  float o_c = cos(o_ph), o_s2 = sin(o_ph);
  o_g += o_A * o_kk * o_c * o_dd;
  float o_hh = -o_A * o_kk * o_kk * o_s2; o_hxx += o_hh * o_dd.x * o_dd.x; o_hxy += o_hh * o_dd.x * o_dd.y; o_hyy += o_hh * o_dd.y * o_dd.y; }
""" + """float2 o_W = o_X - o_g * o_D * otRefr;
float2 o_u1 = o_W / otS1; float2 o_u2 = float2(o_W.x * 0.80 - o_W.y * 0.60, o_W.x * 0.60 + o_W.y * 0.80) / otS2 + 0.37;
float o_mk = saturate(0.5 + 0.5 * sin(o_W.x * 0.31 + 1.7 * sin(o_W.y * 0.23)) * sin(o_W.y * 0.27 - 1.3 * sin(o_W.x * 0.19)));
"""
    col = _cu(m, PRE + """float3 o_a = Texture2DSample(otTD, otTDSampler, o_u1).rgb; float3 o_b = Texture2DSample(otTD, otTDSampler, o_u2).rgb;
float3 o_t = lerp(o_a, o_b, o_mk);
float o_l = dot(o_t, float3(0.3, 0.59, 0.11));
float3 o_kh = otKh;
float o_sw = otSurf + otSwA * (0.55 * sin(otTm * 0.85 + o_X.x * 0.04) + 0.3 * sin(otTm * 1.37 - o_X.x * 0.09 + 1.3) + 0.15 * sin(otTm * 2.3 + o_X.x * 0.21));
float o_hz = otWP.z - o_sw;                                         // cm above the swash line
float o_wet = 1.0 - smoothstep(0.0, otWetCm, o_hz - 1.0);          // wet band above the water edge
float o_fn = saturate(0.5 + 0.5 * sin(o_X.x * 5.3 + 2.0 * sin(o_X.y * 3.1 + otTm)) * sin(o_X.y * 4.1 + 2.0 * sin(o_X.x * 2.7 - otTm * 1.3)));
float o_fw = lerp(1.0, 0.3 + 1.9 * saturate(0.5 + 0.5 * sin(o_X.x * 1.3 + 2.0 * sin(o_X.x * 0.37 + otTm * 0.2))), saturate(otLace));
float o_foam = smoothstep(2.2 * o_fw, 0.2, abs(o_hz + 0.6 * o_fw)) * smoothstep(0.25 + 0.2 * saturate(otLace), 0.65, o_fn);   // broken foam line at the moving edge
float3 o_c3 = saturate(o_kh * (0.50 + otKg * o_l) + (o_t - o_l) * 0.4);
o_c3 *= lerp(1.0, 0.62, o_wet * step(-1.0, o_hz));
float o_bar = saturate(0.5 + 0.5 * sin(o_X.y * 0.19 + 1.7 * sin(o_X.x * 0.045) + 0.8 * sin(o_X.x * 0.11 + o_X.y * 0.05)));
o_c3 *= lerp(1.0, 0.78 + 0.5 * smoothstep(0.35, 0.8, o_bar), otBars * step(o_hz, -1.0));
float o_lc = pow(saturate(1.0 - abs(sin(o_X.x * 7.1 + 3.0 * sin(o_X.y * 5.3 + otTm * 0.4)) * sin(o_X.y * 6.7 + 3.0 * sin(o_X.x * 4.9 - otTm * 0.3)))), 10.0);
float o_lace = otLace * o_lc * smoothstep(0.5, 2.5, o_hz) * (1.0 - smoothstep(3.0, otWetCm, o_hz)) * smoothstep(0.3, 0.7, o_fn);
""" + _sand_deep() + """return lerp(o_c3, float3(0.92, 0.94, 0.93), saturate(o_foam * 0.85 + o_lace * 0.7));""", common + [("otTD", TD)], E.CustomMaterialOutputType.CMOT_FLOAT3, -800, 0)
    MEL.connect_material_property(col, "", MP.MP_BASE_COLOR)
    nrm = _cu(m, PRE + """float3 o_n1 = Texture2DSample(otTN, otTNSampler, o_u1).rgb * 2.0 - 1.0; float3 o_n2 = Texture2DSample(otTN, otTNSampler, o_u2).rgb * 2.0 - 1.0;
float3 o_n = lerp(o_n1, o_n2, o_mk); return normalize(float3(o_n.xy * otNs, max(o_n.z, 0.2)));""", common + [("otTN", TN), ("otNs", P("OT_SandNormal", "1.0", 680))], E.CustomMaterialOutputType.CMOT_FLOAT3, -800, 200)
    MEL.connect_material_property(nrm, "", MP.MP_NORMAL)
    rgh = _cu(m, PRE + SWS + "return lerp(0.9, 0.22, o_wet * step(-1.0, o_hz));", common, E.CustomMaterialOutputType.CMOT_FLOAT1, -800, 300)
    MEL.connect_material_property(rgh, "", MP.MP_ROUGHNESS)
    cau = _cu(m, PRE + RIPSRC + """float3 o_rgb = 0.0;
for (int o_ch = 0; o_ch < 3; o_ch++) {
  float o_cl[2];
  for (int o_L = 0; o_L < 2; o_L++) {
    float o_mkc = saturate(0.5 + 0.5 * sin(o_W.x * 0.17 + 1.9 * sin(o_W.y * 0.13 + o_L)) * sin(o_W.y * 0.15 - 1.7 * sin(o_W.x * 0.11)));
    float o_cs = otCell * (o_L == 0 ? 1.0 : 1.37) * (0.7 + 1.5 * o_mkc); float o_an = o_L == 0 ? 0.3 : 2.1;
    float2 o_pan = float2(cos(o_an), sin(o_an)) * otTm * otPan * (o_L == 0 ? 1.0 : 0.73);
    float2 o_q = o_W + (o_g + o_rg * otRipD) * otDist + o_pan; if (o_L == 1) o_q = float2(o_q.x * 0.4536 - o_q.y * 0.8912, o_q.x * 0.8912 + o_q.y * 0.4536);   // layer 2 at 63 deg
    float o_dpt = smoothstep(2.0, 40.0, otZ - otWP.z);   // shallow: thinner, fainter lines
    o_q += otWarp * float2(sin(o_q.y * 2.3 + otTm * 0.7 + o_L * 3.1) + 0.5 * sin(o_q.y * 5.1 - otTm * 1.1 + o_q.x * 1.7), sin(o_q.x * 2.1 - otTm * 0.6 + o_L * 1.3) + 0.5 * sin(o_q.x * 4.7 + otTm * 0.9 - o_q.y * 1.9));
    float2 o_p = (o_q + (o_ch - 1) * otSplit * float2(0.7, 0.7)) / o_cs + o_L * 17.3;
    float2 o_ip = floor(o_p); float2 o_fp = frac(o_p); float o_f1 = 8.0, o_f2 = 8.0;
    for (int o_y = -1; o_y <= 1; o_y++) for (int o_x = -1; o_x <= 1; o_x++) {
      float2 o_c = o_ip + float2(o_x, o_y);
      float2 o_h = frac(sin(float2(dot(o_c, float2(127.1, 311.7)), dot(o_c, float2(269.5, 183.3)))) * 43758.5453);
      float2 o_pt = float2(o_x, o_y) + 0.5 + 0.42 * sin(otTm * otWob + 6.2831 * o_h) - o_fp;
      float o_dd = dot(o_pt, o_pt);
      if (o_dd < o_f1) { o_f2 = o_f1; o_f1 = o_dd; } else if (o_dd < o_f2) { o_f2 = o_dd; } }
    float o_e = sqrt(o_f2) - sqrt(o_f1);
    float o_wv = 1.0 + otLV * sin(o_q.x * 3.7 / o_cs + o_q.y * 1.3 + o_L * 2.0) * sin(o_q.y * 4.1 / o_cs - o_q.x * 0.9 - o_L); o_wv = max(o_wv, otLMin);
    float o_jn = 1.0 + otJn * smoothstep(0.38, 0.62, sqrt(o_f1));
    float o_wd = otWid * o_wv * lerp(0.45, 1.0, o_dpt); o_cl[o_L] = o_jn * lerp(0.4, 1.0, o_dpt) * (2.0 * (1.0 - smoothstep(0.0, o_wd * 0.35, o_e)) + 0.3 * (1.0 - smoothstep(0.0, o_wd * 1.6, o_e))); }
  o_rgb[o_ch] = max(o_cl[0], o_cl[1]) * 0.55 + min(o_cl[0], o_cl[1]) * 0.45; }
float o_brk2 = saturate(0.5 + 0.5 * sin(o_W.x * 1.9 + 2.0 * sin(o_W.y * 1.3 + otTm * 0.21)) * sin(o_W.y * 1.7 - 2.0 * sin(o_W.x * 1.1 - otTm * 0.17)));
float o_big2 = saturate(0.5 + 0.5 * sin(o_W.x * 0.21 + 2.3 * sin(o_W.y * 0.16 - otTm * 0.05)) * sin(o_W.y * 0.19 - 2.1 * sin(o_W.x * 0.14 + otTm * 0.04)));
o_rgb *= (0.3 + 0.7 * o_brk2) * smoothstep(0.1, 0.7, o_big2) * saturate(abs(otCV.z) * 2.2 - 0.15) * saturate(1.0 - otCPD / otCF);
float o_calm = saturate(0.5 + 0.5 * sin(o_W.x * 0.083 + 2.6 * sin(o_W.y * 0.061 + otTm * 0.02)) * sin(o_W.y * 0.071 - 2.4 * sin(o_W.x * 0.052 - otTm * 0.015)));
o_rgb *= lerp(1.0, 0.12 + 0.88 * smoothstep(0.3, 0.75, o_calm), otCalm);
float o_under = smoothstep(otZ - 2.0, otZ - 10.0, otWP.z);
return otCl * (1.0 + o_rgb * otK * o_under);""", common + [("otCl", col), ("otZ", P("OT_WaterZ", "-20", 740)), ("otK", P("OT_CausticK", "2.0", 800)), ("otCell", P("OT_CellM", "0.8", 860)),
              ("otPan", P("OT_PanMS", "0.06", 920)), ("otWob", P("OT_Wobble", "0.9", 980)), ("otWid", P("OT_LineW", "0.22", 1040)), ("otSharp", P("OT_LineSharp", "3.0", 1100)),
              ("otDist", P("OT_Distort", "1.5", 1160)), ("otSplit", P("OT_RGBSplit", "0.012", 1220)), ("otWarp", P("OT_Warp", "0.12", 1280)), ("otLV", P("OT_LineVar", "0.0", 1310)), ("otJn", P("OT_Junc", "0.0", 1330)), ("otLMin", P("OT_LineMin", "0.0", 1350)), ("otCV", _x(m, E.MaterialExpressionCameraVectorWS, -1400, 1340)), ("otRipD", P("OT_RipRefr", "1.0", 1880))] + _rip_ins(m, -1600, 1900), E.CustomMaterialOutputType.CMOT_FLOAT3, -800, 400)
    MEL.connect_material_property(cau, "", MP.MP_BASE_COLOR)
    MEL.recompile_material(m); EAL.save_loaded_asset(m); return p

def seafar():
    p = f"{D}/M_OT_SeaFar"
    if EAL.does_asset_exist(p): EAL.delete_asset(p)
    m = AT.create_asset("M_OT_SeaFar", D, E.Material, E.MaterialFactoryNew())
    wp = _x(m, E.MaterialExpressionWorldPosition, -1200, 0); tm = _x(m, E.MaterialExpressionTime, -1200, 80); pd = _x(m, E.MaterialExpressionPixelDepth, -1200, 240)
    nrm = _cu(m, """float2 o_W = otWP.xy * 0.01; float2 o_cg = 0.0; float o_fade = saturate(1.0 - otPD / 60000.0);
for (int o_k = 0; o_k < 4; o_k++) { float o_fq = 0.6 * pow(1.83, o_k); float2 o_d1 = float2(cos(o_k * 1.9 + 0.4), sin(o_k * 1.9 + 0.4)); float2 o_d2 = float2(-o_d1.y, o_d1.x);
  float o_sp = sqrt(9.81 / o_fq) * 0.6; o_cg += saturate(1.0 - otPD * o_fq / otFF2) * (o_d1 * cos(dot(o_W, o_d1) * o_fq + otTm * o_sp * o_fq) + 0.6 * o_d2 * cos(dot(o_W, o_d2) * o_fq * 1.31 - otTm * o_sp * o_fq * 0.9)) * otChop / (1.0 + o_k); }
return normalize(float3(-o_cg * o_fade, 1.0));""", [("otWP", wp), ("otTm", tm), ("otPD", pd), ("otChop", _sp(m, "OT_Chop", dv("FARCHOP", "0.05"), -1200, 160)), ("otFF2", _sp(m, "OT_FarOct", dv("FAROCT", "1e12"), -1200, 200))], E.CustomMaterialOutputType.CMOT_FLOAT3, -700, 0)
    MEL.connect_material_property(nrm, "", MP.MP_NORMAL)
    col = _cu(m, """float o_d = max(abs(otWP.x), abs(otWP.y)) - otH; float o_t = saturate(o_d / otBl);
return lerp(otNear, otFar, o_t);""", [("otWP", wp), ("otH", _sp(m, "OT_GridHalf", dv("GRIDHALF", "1500"), -1200, 320)), ("otBl", _sp(m, "OT_Blend", dv("FARBLEND", "7000"), -1200, 380)),
              ("otNear", _x(m, E.MaterialExpressionConstant3Vector, -1200, 440, constant=E.LinearColor(*json.loads(dv("NEARCOL", "[0.02, 0.10, 0.11]")), 1))),
              ("otFar", _x(m, E.MaterialExpressionConstant3Vector, -1200, 500, constant=E.LinearColor(*json.loads(dv("FARCOL", "[0.02, 0.09, 0.16]")), 1)))], E.CustomMaterialOutputType.CMOT_FLOAT3, -700, 200)
    MEL.connect_material_property(col, "", MP.MP_BASE_COLOR)
    MEL.connect_material_property(_x(m, E.MaterialExpressionConstant, -700, 280, r=float(dv("FARROUGH", "0.04"))), "", MP.MP_ROUGHNESS)
    MEL.connect_material_property(_x(m, E.MaterialExpressionConstant, -700, 340, r=float(dv("FARSPEC", "0.5"))), "", MP.MP_SPECULAR)
    if dv("FAREDGE", ""):
        y0_, f_ = [float(v_) for v_ in dv("FAREDGE", "").split(",")]
        m.set_editor_property("blend_mode", E.BlendMode.BLEND_MASKED)
        sp_ = _x(m, E.MaterialExpressionScreenPosition, -1200, 720)
        om = _cu(m, """float o_a = saturate((otY0 - otWP.y) / otF); o_a = o_a * o_a * (3.0 - 2.0 * o_a);
float2 o_p = otSP.xy * 1000.0 + frac(otT * 7.31) * 97.0; float o_n = frac(sin(dot(o_p, float2(12.9898, 78.233))) * 43758.5453);
return (o_a > o_n) ? 1.0 : 0.0;""", [("otWP", wp), ("otY0", _x(m, E.MaterialExpressionConstant, -1200, 600, r=y0_)), ("otF", _x(m, E.MaterialExpressionConstant, -1200, 660, r=f_)), ("otSP", sp_), ("otT", tm)], E.CustomMaterialOutputType.CMOT_FLOAT1, -700, 420)
        MEL.connect_material_property(om, "", MP.MP_OPACITY_MASK)
    MEL.recompile_material(m); EAL.save_loaded_asset(m); return p


def hide_ball():
    EAL.load_asset(SYS); out = []
    for o in E.ObjectIterator(E.NiagaraRendererProperties):
        try: pth = o.get_path_name()
        except Exception: continue
        if f"/{SN}.{SN}:ShallowWaterCollisionParticles" in pth and "RendererProperties" in pth and not pth.endswith("_MIC") and "EditorOnly" not in pth:
            try: o.modify(); o.set_editor_property("is_enabled", False); out.append(pth[-60:])
            except Exception as e_: out.append("x " + repr(e_)[:80])
    return out


def _renderers():
    """(path, renderer, material name) of the shore system's water and floor mesh renderers"""
    for o in E.ObjectIterator(E.NiagaraRendererProperties):
        try: pth = o.get_path_name()
        except Exception: continue
        if f"/{SN}.{SN}:ShallowWater" not in pth or "MeshRendererProperties" not in pth or pth.endswith("_MIC") or "EditorOnly" in pth: continue
        try: om = o.get_editor_property("OverrideMaterials")
        except Exception: continue
        if om: yield pth, o, str(om[0].get_editor_property("ExplicitMat"))


def snapshot():
    """remember which renderer draws what: rebuilding the materials empties the slots of a system that is already loaded"""
    EAL.load_asset(SYS); return {p: c for p, _, c in _renderers()}


def wire(lookp, floorp):
    s = EAL.load_asset(SYS); lm = EAL.load_asset(lookp); fm = EAL.load_asset(floorp); done = []
    for o in E.ObjectIterator(E.NiagaraRendererProperties):
        try: pth = o.get_path_name()
        except Exception: continue
        if f"/{SN}.{SN}:ShallowWater" not in pth or "MeshRendererProperties" not in pth or pth.endswith("_MIC") or "EditorOnly" in pth: continue
        try: om = o.get_editor_property("OverrideMaterials")
        except Exception: continue
        if not om: continue
        cur = str(om[0].get_editor_property("ExplicitMat"))
        if cur == "None": cur = SNAP.get(pth, cur)
        new = lm if "WaterMaterial" in cur and "Debug" not in cur else (fm if "Debug" in cur or "M_OT_SWFloor" in cur else (lm if "M_OT_SWLook" in cur else None))
        if new is None: done.append([pth[-60:], "skip " + cur[-60:]]); continue
        x = om[0]; x.set_editor_property("ExplicitMat", new); om[0] = x
        o.modify(); o.set_editor_property("OverrideMaterials", om)
        done.append([pth[-60:], str(o.get_editor_property("OverrideMaterials")[0].get_editor_property("ExplicitMat"))[-50:]])
    s.modify(); EAL.save_loaded_asset(s, False); return done


try:
    SNAP = snapshot()
    lp = look(); fp = floor(); REP["sand"] = sandplain()
    REP["seafar"] = seafar()
    REP["ball"] = hide_ball()
    REP["wired"] = wire(lp, fp)
except Exception:
    REP["err"] = traceback.format_exc()[-1500:]
finally:
    OT_REPORT = REP
