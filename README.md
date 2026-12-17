# OpenTide Water Kit (v0.3 beta)

![A live, simulated shore made with OpenTide](Docs/images/shore_low.jpg)

**[Download the ready-to-use version for Unreal 5.8 on Windows](https://github.com/dpdstudiohq/OpenTide/releases/latest)**, no compiling needed.

**[Watch the 2-minute tutorial on YouTube](https://youtu.be/sdjdBYXQOYw)**: install, first beach and the foam dial.

A free, open-source (MIT) water kit for Unreal Engine 5.8 on Windows.
Made for cinematic shots: a simulated shore with foam that travels with the waves, pools and ponds, terrace spills and falls,
and boats or sleds cutting wakes.

**Beta:** built and tested on one PC (16 GB graphics card). Please report what breaks on yours.
Made with the help of AI tools.

## Features
- **Foam, first-class**
  - Wake foam trails: built from any actor's path in a Level Sequence. White water at the hull, stretching wider and dissolving
    with age, exactly in sync with the sequence (deterministic, renders the same every time in Movie Render Queue).
  - Edge foam: collects where water meets rock or walls (mesh distance fields: no painting needed).
  - Flow foam: foam advected along the flow direction (flow-map style two-phase blend), drifting instead of sitting still.
  - Churn foam: thick outward-rolling foam where falls hit the water.
- **Water surface**: Single Layer Water material, shallow-to-deep colour, two-layer wave normals.
- **Spills and falls**: flow-streak material for water sheets pouring over lips between terraces.
- **Wet waterline decals**: damp darkening that fades upward, a broken mineral line, lapping foam flecks, pale shallow edge.
- **AI-paint mask pass**: a post-process pass that renders water as a white matte (custom stencil 77) for hybrid/AI compositing.
- **Shore water**: a simulated beach swell on Epic's Niagara Fluids: breakers, white foam that travels with the waves, rings round rocks,
  wet sand and open sea to the horizon. One click builds an example level. See [Docs/SHORE.md](Docs/SHORE.md).

## Install
1. Download the zip from [Releases](https://github.com/dpdstudiohq/OpenTide/releases/latest) and copy the `OpenTide` folder into your project's `Plugins` folder.
2. The plugin has a small C++ part. If your copy has no `Binaries` folder, compile it once. In a C++ project, rebuild the project. Otherwise run:
   ```
   <Engine>/Engine/Build/BatchFiles/RunUAT.bat BuildPlugin -Plugin="<path>/OpenTide.uplugin" -Package="<output folder>/OpenTide" -TargetPlatforms=Win64
   ```
   and use the output folder as the plugin. This needs Visual Studio 2022 Build Tools with C++ (free).
3. Enable OpenTide in the editor and restart it. The Epic plugins it needs come on with it.

## First steps

![Tools > OpenTide > Build shore example](Docs/images/menu.png)

- **Shore:** Tools > OpenTide > Build shore example. To see the water move in the editor, choose **Simulate** from the Play button's menu (Alt+S). The full rolling swell plays when you render the shot with Movie Render Queue. Dials and details: [Docs/SHORE.md](Docs/SHORE.md).
- **Pool, spill and wake:** in the editor's Python console:
  ```python
  import opentide
  opentide.build_materials()          # makes /Game/OpenTide/Materials
  opentide.build_test_map()           # makes /Game/OpenTide/Maps/OT_TestPool: one pool, a terrace fall, a sled pass
  ```
- **Wake foam for your own shot:**
  ```python
  opentide.wake_from_sequence("/Game/Seq/MyShot", "MyBoat", water_z_cm=2900)
  ```
Everything the kit makes goes into your project under `/Game/OpenTide`.

## Requirements
- Unreal Engine 5.8, Windows.
- Epic's Niagara Fluids (beta) and Water (experimental) plugins, which come with the engine.
- Mesh Distance Fields on (default with Lumen) for edge foam.

## Licence
MIT, see `LICENSE`. Third-party notes in `THIRD_PARTY.md`.

## Status of the pool and wake tools
Working and tested on the test map (`OT_TestPool`, close camera + a chase-distance camera ~40-65 m out):
- Wake foam ribbons: broken white core + two diverging crest arms, widening and dissolving over ~7 s; driven by the
  sequence (`add_time_track`), so Movie Render Queue renders are deterministic. Reads at chase distance.
- Water surface (Single Layer Water) with edge foam (distance fields) and flow foam; churn pad; rim decal; AI mask stencil.

In progress / known issues:
- Wakes on a real chase level (`wake_from_sequence` / `sequence_path`): follows the sled and splits at jumps, but segment ends
  are cut square and motion blur smears the young foam. Next: taper the ribbon ends, softer young foam.
- Spill sheet over lips reads weakly; Niagara splash/spray not built yet.

## Gotchas found while building (UE 5.8)
- Scripting channels have no `evaluate()`; read keys with `get_time(MovieSceneTimeUnit.DISPLAY_RATE)` and interpolate.
- The OBJ importer keeps centimetres and Z-up but mirrors Y; mirroring flips the face winding, so flip it back.
- Static mesh actors spawn with Static mobility; Sequencer cannot move them until set to Movable.
- A VectorParameter's default pin is RGB (float3) in a Custom node; pass alpha through the "A" pin.
- `create_asset` returns None if the asset exists; delete or reuse first.
- "Failed to compile ... SingleLayerWater requires the output node" warnings appear while the graph is still being built;
  they are transient if the final compile is clean.
- **Nanite + translucency = Default Material.** If your project imports meshes with Nanite on (the UE 5.8 default in many
  templates), a Nanite mesh carrying a translucent material (wake ribbons, spill sheets, churn) renders the engine's
  Default Material in game and in Movie Render Queue: an opaque, flat, lit band. The editor viewport can still look right,
  so the only clue is in the render log: `Invalid material [...] used on Nanite static mesh [...]`. The kit now calls
  `opentide.kit.no_nanite(mesh)` on every mesh it generates for a translucent material. If you build your own, do the same.
- **"missing usage flag Nanite! Default Material will be used in game"**: an opaque material on a Nanite mesh needs
  `used_with_nanite = True`. The editor sets it lazily; a headless MRQ render will not. Grep render logs for
  `Invalid material` and `missing usage flag` after adding any new asset.
- Wake ribbons need ~12 cm of lift over the still surface. Lower, they dip under the waves and the water's refraction draws
  them as pale bands on the pool floor.
- All kit wakes share one clock (MPC `OT_Time`), so ribbons made for another shot will show in this one: hide them per sequence.

### Wake angle
`wake_from_points(..., angle_deg=19.5)` sets the visible V half-angle (material parameter `WakeAngle`). 19.5° is the Kelvin angle
for slow or displacement hulls. Fast planing craft show a narrower visible wake: the angle falls roughly as 1/Froude at high speed
(Rabaud & Moisy 2013), so chase-speed sleds look truer at about 10-12°. Faint outer arms at 19.5° are always drawn. Size the ribbon
to hold the outer arms: width ≈ 2 × tan(19.5°) × speed × ~1.2 s.

