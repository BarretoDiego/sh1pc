# sh1pc Procedural HQ Map Generator (`pc_port/tools/mapgen/`)

Generates high-quality glTF 2.0 `.glb` world chunks (`pc_port/build/gamedata/load/BG/<IPD>.glb`) directly from the Silent Hill 1 (USA) disc image using Blender 5.1.2 headless (`bmesh`) + vectorized NumPy PBR texture synthesis.

## Pipeline Overview

1. **CC0 PBR Base Library (`fetch_pbr.py`)**
   Downloads 8 CC0 Poly Haven 1K PBR material packs (`asphalt`, `concrete`, `brick`, `wood`, `grass`, `rust_metal`, `plaster`, `roof`) into `pc_port/build/mapgen_pbr_cache/` (gitignored) and writes `CREDITS.md`.
2. **Texture & PBR Synthesis (`textures.py`)**
   - Composites non-overlapping CLUT palette rows per TIM page into minimal materials (reducing ~25–39 PS1 materials per chunk down to ~4–10 draws).
   - Consumes AI-generated textures from `pc_port/build/gamedata/hqtex/exterior/` (2K PBR packs) and `pc_port/build/gamedata/hqtex/interior/index.json` (piece replacements) whenever present, preserving exact original UV layout.
   - Fallback for remaining tiles: UV-island edge-clamped 4× Lanczos-3 upscale (zero cross-tile bleed), bilateral PS1 4-bit de-dithering, edge-protected CC0 PBR micro-grain injection, multi-scale normal map (`512×512`), and packed ORM (`R=AO, G=Roughness, B=Metallic`, `512×512`).
3. **Geometry Enhancement (`geometry.py`)**
   - Preserves original PS1 quad topology and pins all open boundary edges (watertight seams across chunks and modules, zero collision drift).
   - Role-aware beveling (`segments=2` architectural corners with automatic UV-seam snapping), curved-surface & slender-prop/tree silhouette subdivision, subtle ground micro-undulation, and area+angle-weighted split normals.
   - Merges geometry by composite material (1 mesh/draw per material) while preserving `COL_*` collision reference nodes and `BILLBOARD_t<type>__i<N>` empty nodes intact.
4. **Batch Orchestration (`build_map.py`, `run_batch.py`)**
   - Validates every GLB against `pc_world_mesh.c` limits and writes `REPORT.md`.

## Usage

```bash
# 1) Fetch CC0 Poly Haven PBR textures (cached in pc_port/build/mapgen_pbr_cache/)
python3 -I pc_port/tools/mapgen/fetch_pbr.py

# 2) Generate spawn neighborhood only (THRFF03 + 8 neighbors)
/Applications/Blender.app/Contents/MacOS/Blender -b -P pc_port/tools/mapgen/build_map.py -- THRFF03 --neighbors 1

# 3) Batch generate all 493 disc IPDs in parallel (6 workers) and update REPORT.md
python3 -I pc_port/tools/mapgen/run_batch.py --all --workers 6
```
