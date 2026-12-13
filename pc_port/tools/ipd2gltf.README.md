# ipd2gltf

Exports Silent Hill 1 map chunks (`.IPD`) to glTF binary (`.glb`) for Blender. First step of the
high-poly world replacement: artists get the original static geometry, instance placement,
textures and collision reference to model replacements in place.

Pure Python 3 stdlib (no numpy / Pillow). Companion `sh_disc.py` reads files straight from the raw disc image.

**Copyright:** output is extracted game data. Write it OUTSIDE the repository.

## Usage

```
# one chunk straight from the disc (.bin or .cue)
python3 -I ipd2gltf.py --disc "Silent Hill (USA).bin" THRFF03 -o OUT --collision

# chunk + 8 neighbours, one merged GLB, textures also dumped as PNG, instance/model report
python3 -I ipd2gltf.py --disc "Silent Hill (USA).bin" THRFF03 --neighbors 1 -o OUT \
    --collision --merge opening_street.glb --png-dir OUT/tex --models --report OUT/report.json

# from an extracted tree (needs BG/*.IPD, BG/*.PLM, BG/*.TIM)
python3 -I ipd2gltf.py --tree EXTRACTED THRFF03 THRFE03 -o OUT --collision --collision-file

# extract the BG directory (target dir must be empty)
python3 -I sh_disc.py extract "Silent Hill (USA).bin" EMPTY_DIR --dir BG
python3 -I sh_disc.py list "Silent Hill (USA).bin" --dir BG --glob 'THR*.IPD'
```

Options: `--neighbors N`, `--merge FILE`, `--no-per-chunk`, `--collision`, `--collision-file`,
`--col-wall-height H` (default 2.5), `--scale S`, `--origin world|chunk`,
`--vertex-colors shade|none`, `--uv-edge inclusive|raw`, `--flip-winding`, `--png-dir`,
`--report`, `--models`, `--list`.

Chunk names are `<TAG><XX><ZZ>`: XX and ZZ are signed hex bytes, one cell = 40x40 world units.
`THRFF03` is cell (-1, 3), the new-game spawn area of map0_s00 (inferred from cutscene
positions in `src/maps/map0_s00/map0_s00_2.c`).

## Coordinate conventions

- Game space: right-handed, Q23.8 fixed point, X right, **Y down**, Z forward.
- glTF output = `(x, -y, -z) / 256 * scale` (a proper rotation, no mirroring). 1 unit = 1 world unit,
  which looks like roughly 1 metre (not verified against Harry's height).
- In Blender (glTF importer, Z up): Blender X = game X, Blender Y = game Z, Blender Z = up.
  Plan view has game +X right and game +Z up the screen.
- Chunks are placed at their world cell origin (`cell * 40` on X/Z), so adjacent files line up.
  `--origin chunk` puts the chunk at 0,0,0.
- Winding needs no flip (geometric normal agrees with baked normals on all triangles tested).

## Scene layout

- Root node `<CHUNK>`; children:
  - `<model>__i<N>`: one node per placed instance (3x3 Q12 rotation + Q8 translation), mesh shared per model.
    `extras`: model, source (`ipd` local LM or `global_plm`), buffer, slot.
  - `BILLBOARD_t<type>__i<N>`: empties at billboard sprite positions.
  - `COL_<chunk>_walls`, `COL_<chunk>_poles` (with `--collision`).
- Materials are per (TIM, CLUT row). PNGs embedded in the GLB, nearest sampling, alpha MASK 0.5
  (texel 0x0000 transparent), BLEND for semi-transparent primitives.
- UVs are resolved to 0..1 from texel coordinates; quads are split (0,1,2)+(1,3,2).
- `COLOR_0` is a stand-in shade computed from baked normals and a fixed light.
  **The game has no baked vertex colours in world geometry**; it lights per frame from normals and
  `g_WorldEnvWork`. Use `--vertex-colors none` to omit it.

## Collision reference (`COL_*`)

From the IPD collision block (offset 0x54). Wall segments become vertical quads extruded up by
`--col-wall-height`; cylinders become 12-sided prisms. These are alignment aids, not exact volumes.

## Props vs merged (THR chunks)

- Ground: 8x8 / 4x8 flat tiles from the global PLM (`THR0001`..), separate instances.
- Buildings: 8-unit wide modules local to the IPD (`THR59xx`, `THR20xx`, `THR58xx`, `THRB4xx`, ...).
  Details such as the **mailbox, stairs and door frames are merged into these modules**.
- **Cars are merged into road-patch modules** (`THR5806`, `THR5807` in THRFE03); no standalone car model.
- Separate instances: lamp posts/signal arms `THR0037`, signs `THR0036/38/39`, `THR0034`, `TREE02`,
  `LEAF_*`, small local props (`5906_4_N`, `SIGN*`, `W1`, `DOOR2`, `B4xx_*_N`, ...).
- Use `--models` for the per-chunk model table with instance counts, triangle counts and sizes.

## Known gaps

- Vertex colours are not original (see above); unit scale assumed ~1 m.
- Collision: wall height/pole height approximate; ground surfaces, slopes and wall enable flags not exported.
- Billboards are empties only. Semi-transparency is approximated with alpha 0.5.
- Half-page ("H") UV overflow handling untested (no hits in tested chunks).
- LM v7 (wide) not supported. Only THR chunks of the USA disc were tested; interior tags untested.
- Blender prints an unrelated extension-incompatibility traceback on headless runs; harmless.
