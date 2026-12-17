"""OpenTide shore example (MIT): one beach, one swell, one boulder. 240 m of simulated water, 20 s, ready to render."""
import json, math, os
import unreal as E
from . import DEST, RES, build_look, defaults, settings, water

EAL = E.EditorAssetLibrary; AT = E.AssetToolsHelpers.get_asset_tools(); MEL = E.MaterialEditingLibrary; MP = E.MaterialProperty
MAP = f"{DEST}/OT_ShoreExample"; SEQ = f"{DEST}/OT_ShoreExample_Seq"; CFG = f"{DEST}/OT_ShoreExample_Render"
SHOT = {"SW_GRID": "240", "SW_RES": "1024", "SW_SRC": "0,-3000,5,24000,400,300", "SW_SRCSINE": "40,6", "SW_BOULDER": "500,-1000,3.5", "SW_SECS": "23",
        "SW_FAROVER": "9300", "SW_FARZ": "50", "SW_FAROVERSIDE": "4000", "SW_SUNPITCH": "40", "SW_SUNYAW": "68", "SW_EXPO": "-1.35"}


def _x(m, cls, x, y, **kw):
    e = MEL.create_material_expression(m, cls, x, y)
    for k, v in kw.items(): e.set_editor_property(k, v)
    return e


def _code(m, code, ins, out, x, y):
    c = _x(m, E.MaterialExpressionCustom, x, y, code=code, output_type=out); names = []
    for n, _ in ins:
        ci = E.CustomInput(); ci.set_editor_property("input_name", n); names.append(ci)
    c.set_editor_property("inputs", names)
    for n, (src, pin) in ins: MEL.connect_material_expressions(src, pin, c, n)
    return c


def _import(file, name, mesh=False):
    path = f"{DEST}/{name}"
    if not EAL.does_asset_exist(path):
        t = E.AssetImportTask()
        for k, v in (("filename", f"{RES}/{file}"), ("destination_path", DEST), ("destination_name", name), ("automated", True), ("save", True), ("replace_existing", True)): t.set_editor_property(k, v)
        if mesh:
            o = E.FbxImportUI()
            for k, v in (("import_mesh", True), ("import_as_skeletal", False), ("import_materials", False), ("import_textures", False), ("import_animations", False)): o.set_editor_property(k, v)
            o.static_mesh_import_data.set_editor_property("combine_meshes", True); t.set_editor_property("options", o)
        AT.import_asset_tasks([t])
    a = EAL.load_asset(path)
    if a is None and mesh:   # some importers keep the mesh's own name
        for p in EAL.list_assets(DEST, False):
            if name[3:] in p and str(EAL.find_asset_data(p).asset_class_path.asset_name) == "StaticMesh": a = EAL.load_asset(p.split(".")[0])
    if a is None: raise RuntimeError("OpenTide shore: could not import " + file)
    return a


def _material(name, unlit=False):
    p = f"{DEST}/{name}"
    if EAL.does_asset_exist(p): return EAL.load_asset(p), False
    m = AT.create_asset(name, DEST, E.Material, E.MaterialFactoryNew())
    if unlit: m.set_editor_property("shading_model", E.MaterialShadingModel.MSM_UNLIT); m.set_editor_property("two_sided", True)
    return m, True


def _sky():
    cube = _import("kloofendal_48d_partly_cloudy_puresky_2k.hdr", "T_OT_Sky"); m, new = _material("M_OT_Sky", True)
    if new:
        c = _code(m, "float3 d = -V; d.z += 0.12; return TextureCubeSample(T, TSampler, normalize(d)).rgb * 1.2;",
                  [("T", (_x(m, E.MaterialExpressionTextureObject, -900, 0, texture=cube), "")), ("V", (_x(m, E.MaterialExpressionCameraVectorWS, -900, 150), ""))], E.CustomMaterialOutputType.CMOT_FLOAT3, -500, 0)
        MEL.connect_material_property(c, "", MP.MP_EMISSIVE_COLOR); MEL.recompile_material(m); EAL.save_loaded_asset(m)
    return m


def _rock():
    tex = _import("boulder_01_diff_2k.jpg", "T_OT_Boulder"); m, new = _material("M_OT_Boulder")
    if new:   # grey granite, darker and glossier below the waterline
        ts = _x(m, E.MaterialExpressionTextureSample, -700, 0, texture=tex); wp = _x(m, E.MaterialExpressionWorldPosition, -700, 250)
        c = _code(m, "float3 c = lerp(T, dot(T, float3(0.3, 0.59, 0.11)).xxx, 0.85) * float3(1.06, 1.12, 1.20); return c * lerp(1.0, 0.5, smoothstep(18.0, -2.0, P.z));",
                  [("T", (ts, "RGB")), ("P", (wp, ""))], E.CustomMaterialOutputType.CMOT_FLOAT3, -300, 0)
        r = _code(m, "return lerp(0.85, 0.25, smoothstep(18.0, -2.0, P.z));", [("P", (wp, ""))], E.CustomMaterialOutputType.CMOT_FLOAT1, -300, 250)
        MEL.connect_material_property(c, "", MP.MP_BASE_COLOR); MEL.connect_material_property(r, "", MP.MP_ROUGHNESS); MEL.recompile_material(m); EAL.save_loaded_asset(m)
    return m


def _level(system):
    env = os.environ; f = lambda k: float(env[k]); G = f("SW_GRID") * 100.0; H = G / 2
    eas = E.get_editor_subsystem(E.EditorActorSubsystem); les = E.get_editor_subsystem(E.LevelEditorSubsystem); plane = "/Engine/BasicShapes/Plane"
    if not les.new_level_from_template(MAP, env["SW_BASEMAP"]): raise RuntimeError("OpenTide shore: could not create the example level.")

    def spawn(obj, loc, label, scale=None, mat=None):
        a = eas.spawn_actor_from_object(EAL.load_asset(obj) if isinstance(obj, str) else obj, E.Vector(*loc)); a.set_actor_label(label)
        if scale: a.set_actor_scale3d(E.Vector(*scale))
        if mat:
            for i in range(a.static_mesh_component.get_num_materials()): a.static_mesh_component.set_material(i, mat)
        return a

    def light(cls, z, **props):
        a = eas.spawn_actor_from_class(cls, E.Vector(0, 0, z))
        for k, v in props.items(): a.light_component.set_editor_property(k, v)
        return a
    # light: the template's sun and sky light plus our own
    light(E.DirectionalLight, 1000, intensity=8.0, atmosphere_sun_light=True, forward_shading_priority=1).set_actor_label("OT_Sun"); light(E.SkyLight, 500, real_time_capture=True).set_actor_label("OT_SkyLight")
    for a in eas.get_all_level_actors():
        n = a.get_class().get_name(); lab = a.get_actor_label()
        if "Landscape" in n or lab.startswith(("Landscape", "SM_SkySphere")) or n in ("VolumetricCloud", "ExponentialHeightFog"):
            a.set_actor_hidden_in_game(True); a.set_is_temporarily_hidden_in_editor(True); a.set_actor_enable_collision(False)
            try: a.set_editor_property("hidden", True)
            except Exception: pass
        if n == "DirectionalLight": a.set_actor_rotation(E.Rotator(0, -f("SW_SUNPITCH"), f("SW_SUNYAW")), False)
    pp = eas.spawn_actor_from_class(E.PostProcessVolume, E.Vector(0, 0, 0)); pp.set_actor_label("OT_Exposure"); pp.set_editor_property("unbound", True); s = pp.get_editor_property("settings")
    for k, v in (("auto_exposure_method", E.AutoExposureMethod.AEM_MANUAL), ("auto_exposure_bias", f("SW_EXPO")), ("auto_exposure_apply_physical_camera_exposure", False), ("motion_blur_amount", 0.3)):
        s.set_editor_property("override_" + k, True); s.set_editor_property(k, v)
    pp.set_editor_property("settings", s)
    dome = spawn("/Engine/BasicShapes/Sphere", (0, 0, 0), "OT_SkyDome", (6000, 6000, 6000), _sky()); dome.static_mesh_component.set_editor_property("cast_shadow", False)
    # beach: a Landscape from the kit's heightmap
    sand = EAL.load_asset(f"{DEST}/M_OT_SandPlain"); meta = json.load(open(f"{RES}/OT_BeachHM_1009.json")); sxy = meta["scale_xy"]
    made = E.OTKitLibrary.create_landscape_from_png16(f"{RES}/OT_BeachHM_1009.png", E.Vector(0, 0, (meta["zmin"] + meta["zmax"]) / 2 - 10.0), E.Vector(sxy, sxy, (meta["zmax"] - meta["zmin"]) / 512.0))
    land = made[0] if isinstance(made, tuple) else made
    if land is None: raise RuntimeError("OpenTide shore: landscape import failed: " + str(made))
    land.set_actor_label("OT_Beach"); land.set_editor_property("landscape_material", sand)
    spawn(plane, (0, -H - 60000, -600), "OT_SeaBed", (3000, 1200, 1), sand)
    # far sea: opaque planes that fade in over the simulated water
    sea = EAL.load_asset(f"{DEST}/M_OT_SeaFar"); over, side, fz = f("SW_FAROVER"), f("SW_FAROVERSIDE"), f("SW_FARZ")
    for n, x, y, sx, sy in (("S", 0, -H + over - 100000, 4000, 2000), ("W", -H + side - 50000, 0, 1000, G / 100), ("E", H - side + 50000, 0, 1000, G / 100)):
        spawn(plane, (x, y, fz), "OT_SeaFar" + n, (sx, sy, 1), sea).static_mesh_component.set_editor_property("cast_shadow", False)
    # boulder: the tag "collider" makes the simulation flow round it
    bx, by, size = [float(v) for v in env["SW_BOULDER"].split(",")]; b = spawn(_import("boulder_01_2k.fbx", "SM_OT_Boulder", True), (bx, by, 0), "OT_Boulder", mat=_rock()); b.set_actor_rotation(E.Rotator(0, 0, 35), False)
    _, ext = b.get_actor_bounds(False); k = size * 100.0 / (2.0 * max(ext.x, ext.y, ext.z)); b.set_actor_scale3d(E.Vector(k, k, k)); o, ext = b.get_actor_bounds(False)
    floor = E.OTKitLibrary.get_landscape_height_at(land, bx, by); floor = floor[-1] if isinstance(floor, tuple) else floor; floor = floor if isinstance(floor, (int, float)) and not isinstance(floor, bool) else -40.0
    b.set_actor_location(E.Vector(bx, by, floor - (o.z - ext.z) - ext.z * 2 * 0.15), False, False); b.tags = ["collider"]
    # water
    w = spawn(system, (0, 0, 0), "OT_ShoreWater"); nc = w.get_editor_property("niagara_component")
    nc.set_variable_vec2("WorldGridSize", E.Vector2D(G, G)); nc.set_variable_int("ResolutionMaxAxis", int(f("SW_RES"))); nc.set_variable_float("BottomDepth", 30.0)
    ox, oy, top, sx, sy, sz = [float(v) for v in env["SW_SRC"].split(",")]
    nc.set_variable_vec3("OT_SrcOrigin", E.Vector(ox, oy, top - sz / 2)); nc.set_variable_vec3("OT_SrcSize", E.Vector(sx, sy, sz)); nc.set_variable_vec2("OT_SrcVel", E.Vector2D(0, 1))
    for k_, v in (("OT_SrcAngle", 0.0), ("OT_SrcVelMag", 0.0), ("OT_SrcNoiseMult", 0.0), ("OT_SrcNoiseScale", 0.001), ("OT_SrcNoiseSpeed", 0.2)): nc.set_variable_float(k_, v)
    for n in ("ShallowWaterCollisionParticles", "CollisionParticles", "Particles"): nc.set_emitter_enable(n, False)   # the template's demo ball
    cam = eas.spawn_actor_from_class(E.CineCameraActor, E.Vector(-600, 1100, 900)); cam.set_actor_label("OT_Camera"); cam.set_actor_rotation(E.Rotator(0, -9, -63), False)
    E.get_editor_subsystem(E.UnrealEditorSubsystem).set_level_viewport_camera_info(E.Vector(-600, 1100, 900), E.Rotator(0, -9, -63))   # look at the beach right away
    cc = cam.get_cine_camera_component(); cc.set_editor_property("current_focal_length", 28.0); fs = cc.get_editor_property("focus_settings"); fs.set_editor_property("focus_method", E.CameraFocusMethod.DISABLE); cc.set_editor_property("focus_settings", fs)
    return w, cam


def _sequence(w, cam):
    env = os.environ; nf = int(float(env["SW_SECS"]) * 24); folder, name = SEQ.rsplit("/", 1)
    if EAL.does_asset_exist(SEQ): EAL.delete_asset(SEQ)
    q = AT.create_asset(name, folder, E.LevelSequence, E.LevelSequenceFactoryNew()); q.set_display_rate(E.FrameRate(24, 1)); q.set_playback_start(0); q.set_playback_end(nf)
    c = q.add_possessable(cam); sec = c.add_track(E.MovieScene3DTransformTrack).add_section(); sec.set_range(0, nf); ch = sec.get_all_channels()
    for i, v in ((0, -600.0), (1, 1100.0), (2, 900.0), (4, -9.0), (5, -63.0)): ch[i].add_key(E.FrameNumber(0), v)
    # swell: the source box rises and falls on one steady period
    ox, oy, top, _, _, sz = [float(v) for v in env["SW_SRC"].split(",")]; amp, per = [float(v) for v in env["SW_SRCSINE"].split(",")]
    tr = q.add_possessable(w.get_editor_property("niagara_component")).add_track(E.MovieSceneNiagaraVectorParameterTrack); E.OTNiagaraLibrary.set_niagara_track_parameter(tr, "User.OT_SrcOrigin", "vec3")
    try: tr.set_editor_property("channels_used", 3)
    except Exception: pass
    ns = tr.add_section(); ns.set_range(0, nf); nch = ns.get_all_channels()
    for n in range(0, nf + 1, 2):
        for i, v in enumerate((ox, oy, top - sz / 2 + amp * math.sin(2 * math.pi * n / 24.0 / per))): nch[i].add_key(E.FrameNumber(n), v)
    cut = q.add_track(E.MovieSceneCameraCutTrack).add_section(); cut.set_range(0, nf)
    cut.set_camera_binding_id(q.get_portable_binding_id(q, c) if hasattr(q, "get_portable_binding_id") else c.get_binding_id()); EAL.save_loaded_asset(q)


def _preset():
    if not hasattr(E, "MoviePipelinePrimaryConfig"): return None
    folder, name = CFG.rsplit("/", 1); c = EAL.load_asset(CFG) if EAL.does_asset_exist(CFG) else AT.create_asset(name, folder, E.MoviePipelinePrimaryConfig, E.MoviePipelinePrimaryConfigFactory())
    o = c.find_or_add_setting_by_class(E.MoviePipelineOutputSetting); o.output_directory = E.DirectoryPath("{project_dir}/Saved/MovieRenders/OpenTide"); o.file_name_format = "{frame_number_shot}"; o.output_resolution = E.IntPoint(1280, 720)
    for cls in (E.MoviePipelineImageSequenceOutput_PNG, E.MoviePipelineGameOverrideSetting, E.MoviePipelineDeferredPassBase): c.find_or_add_setting_by_class(cls)
    aa = c.find_or_add_setting_by_class(E.MoviePipelineAntiAliasingSetting); aa.set_editor_property("engine_warm_up_count", 120); aa.set_editor_property("render_warm_up_count", 4); EAL.save_loaded_asset(c)
    return CFG


def restyle(values):
    """Rebuild the materials of the open example level with new look dials (foam, colours). The simulation itself is not touched."""
    sub = E.get_editor_subsystem(E.LevelEditorSubsystem); les_map = E.get_editor_subsystem(E.UnrealEditorSubsystem).get_editor_world().get_path_name().split(".")[0]
    if les_map != MAP: sub.load_level(MAP)
    with settings({**SHOT, **values}):
        defaults.apply(); build_look()
    sand, sea = EAL.load_asset(f"{DEST}/M_OT_SandPlain"), EAL.load_asset(f"{DEST}/M_OT_SeaFar")
    for a in E.get_editor_subsystem(E.EditorActorSubsystem).get_all_level_actors():
        lab = a.get_actor_label()
        if lab == "OT_Beach": a.set_editor_property("landscape_material", sand)
        elif lab == "OT_SeaBed": a.static_mesh_component.set_material(0, sand)
        elif lab.startswith("OT_SeaFar"): a.static_mesh_component.set_material(0, sea)
    sub.save_current_level(); return MAP


def build(values):
    if EAL.does_asset_exist(MAP): raise RuntimeError(f"OpenTide shore: {MAP} already exists, nothing was changed. Use opentide.shore.change_look() for new dials, or rename or delete the level to build it again.")
    with settings({**SHOT, **values}):
        defaults.apply()
        with E.ScopedSlowTask(4, "OpenTide: building the shore example") as t:
            t.make_dialog(False)
            t.enter_progress_frame(1, "Water system"); system = water.build_system(DEST)
            t.enter_progress_frame(1, "Materials"); build_look()
            t.enter_progress_frame(1, "Beach level"); w, cam = _level(EAL.load_asset(system))
            t.enter_progress_frame(1, "Sequence"); _sequence(w, cam); cfg = _preset()
        E.get_editor_subsystem(E.LevelEditorSubsystem).save_current_level()
    E.log(f"OpenTide: shore example ready. Open {SEQ} and render it with {cfg}."); return {"map": MAP, "sequence": SEQ, "preset": cfg}
