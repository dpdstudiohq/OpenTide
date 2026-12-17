# OpenTide shore water

A simulated beach: steady swell, breakers, white foam that travels with the waves, rings round a boulder, open sea to the horizon.

## Install
See [README.md](../README.md). You need Unreal Engine 5.8 on Windows. Tested on one PC with a 16 GB graphics card, DirectX 12 and Lumen;
smaller cards are untested. Enable Movie Render Queue too if you want to render the example.

## One click
**Tools > OpenTide > Build shore example.** Or in Python: `import opentide.shore as s; s.build_example()`

It makes everything in `/Game/OpenTide/Shore`: the water, its materials, the level `OT_ShoreExample`, a 23 s sequence and a render preset.
The first build compiles shaders, so give it a few minutes. To see the water live in the editor, choose **Simulate** from the Play button's menu (Alt+S);
playing the sequence in Sequencer alone does not run the simulation. To render, open Movie Render Queue, add `OT_ShoreExample_Seq` and pick
`OT_ShoreExample_Render`. Leave out the first 3 seconds, while the swell settles. The example will not overwrite an existing level.

To try other foam or colours on the finished example: `s.change_look({"OT_FOAM_AMOUNT": "0.40"})`. This covers the foam and colour dials
(`OT_*`, `SWL_*`). The swell, grid, boulder and sun are set when the example is built.

For your own level: `s.build_water()` makes only the water system and its materials.

## Dials
Pass them when building: `s.build_example({"OT_FOAM_AMOUNT": "0.40", "SW_SRCSINE": "25,5"})`

| Dial | Example value | Meaning |
|---|---|---|
| `OT_FOAM_AMOUNT` | 0.22 | Lower = more foam. 0.22 is plenty of white water, 0.40 is lighter, 0.56 is thin patches. |
| `OT_FOAM_FRONT_SPEED` | 0.85 | m/s, how fast foam lines run in toward the beach. |
| `OT_FOAM_RING_SPEED` | 0.75 | m/s, how fast rings spread from the boulder. |
| `OT_FOAM_RING_X`, `OT_FOAM_RING_Y` | boulder position | Centre of the rings, metres. |
| `OT_FOAM_SPLIT_Y` | boulder y - 9 | Seaward of this line (metres) foam follows the fronts, shoreward it follows the rings. |
| `SW_SRCSINE` | 40,6 | Swell height (cm, up and down) and period (seconds). |
| `SW_GRID`, `SW_RES` | 240, 1024 | Width of simulated water (m) and number of cells across. |
| `SW_BOULDER` | 500,-1000,3.5 | x, y in cm, and size in metres. |
| `SW_SUNPITCH`, `SW_SUNYAW`, `SW_EXPO` | 40, 68, -1.35 | Sun height, sun direction, exposure. |
| `SWL_FOAMC`, `SWL_FOAMOP` | [0.90,0.95,0.94], 0.92 | Foam colour and opacity. |

The shore is along x. Negative y is out to sea.

## Measuring the foam speeds for a new shot
The speeds depend on the beach, the swell and the boulder. Do not calculate them: the textbook wave speed, sqrt(g x depth), was about
four times too fast for the foam lines. With wrong speeds, foam patches fade in and out as a wave passes instead of travelling with it.

1. Render about 12 seconds with the default dials.
2. Run the tool with the shot's camera (position in cm, angles in degrees):
   ```
   python Tools/ot_foam_motion_slice.py FRAMES_FOLDER slices.png --cam=-600,1100,900 --yaw=-63 --pitch=-9 --focal=28 --centre=5,-10
   ```
   Moving camera: add `--drift=40,0,0` (cm per second) and, if it keeps turning toward a point, `--aim=600,900`.
   Use `--lines` and `--y` to choose the stretch of water (metres). Leave out `--centre` if there is no boulder.
3. In the picture time runs right and distance runs down. Foam lines are bright diagonals; the red dots show the speeds you passed in.
   Change `--front` and `--ring` until the dots run parallel to the diagonals.
4. Set `OT_FOAM_FRONT_SPEED` and `OT_FOAM_RING_SPEED` to those numbers and render again. The diagonals should now be long and unbroken.

## Known limits
- Cells of about 16 cm (160 m at 1024, or 240 m at 1536) shot a tall water spike up at the boulder. 240 m at 1024 is stable.
- Foam follows the measured speeds, not the simulation's own velocity.
- Fine speckle where the simulated water meets the far sea, and the thickest foam looks flat close up.
- While building you may see one "Handled ensure" message from Niagara about renderer counts. The result is fine.
- Tested on one machine, Unreal 5.8, Windows.
