# Mapgen CC0 PBR Material Credits

The procedural map-enhancement pipeline (`pc_port/tools/mapgen/`) optionally injects
micro-detail albedo and PBR normal/roughness/AO maps derived from the following
**CC0 1.0 Universal (Public Domain)** textures from [Poly Haven](https://polyhaven.com/).

Textures are downloaded at generation time via `pc_port/tools/mapgen/fetch_pbr.py` into
a non-git-tracked cache directory (`pc_port/build/mapgen_pbr_cache/`).

| Material Class | Poly Haven Asset | Author(s) | License | Usage | Source URL |
|---|---|---|---|---|---|
| `asphalt` | Asphalt 02 (`asphalt_02`) | Rob Tuytel | CC0 1.0 | Weathered asphalt road surface micro-detail & PBR maps | https://polyhaven.com/a/asphalt_02 |
| `concrete` | Concrete Floor Worn 001 (`concrete_floor_worn_001`) | Dimitrios Savva, Rico Cilliers | CC0 1.0 | Worn sidewalk & concrete slab micro-detail & PBR maps | https://polyhaven.com/a/concrete_floor_worn_001 |
| `brick` | Brick Wall 001 (`brick_wall_001`) | Rob Tuytel, Dimitrios Savva | CC0 1.0 | Aged exterior brick wall micro-detail & PBR maps | https://polyhaven.com/a/brick_wall_001 |
| `wood` | Wood Planks Dirt (`wood_planks_dirt`) | Rob Tuytel | CC0 1.0 | Weathered wood planks, fences & siding micro-detail & PBR maps | https://polyhaven.com/a/wood_planks_dirt |
| `grass` | Sparse Grass (`sparse_grass`) | Amal Kumar | CC0 1.0 | Overgrown patchy grass & damp soil micro-detail & PBR maps | https://polyhaven.com/a/sparse_grass |
| `rust_metal` | Rust Coarse 01 (`rust_coarse_01`) | Dimitrios Savva, Rico Cilliers | CC0 1.0 | Weathered/rusted metal, poles, shutters & cars PBR maps | https://polyhaven.com/a/rust_coarse_01 |
| `plaster` | Damaged Plaster (`damaged_plaster`) | Amal Kumar | CC0 1.0 | Cracked grimy plaster & stucco walls micro-detail & PBR maps | https://polyhaven.com/a/damaged_plaster |
| `roof` | Grey Roof Tiles (`grey_roof_tiles`) | Rob Tuytel | CC0 1.0 | Weathered roof tiles & shingles micro-detail & PBR maps | https://polyhaven.com/a/grey_roof_tiles |

## Direct Asset File URLs

### `asphalt` — Asphalt 02 (`asphalt_02`)
- **diffuse**: https://dl.polyhaven.org/file/ph-assets/Textures/jpg/1k/asphalt_02/asphalt_02_diff_1k.jpg
- **normal**: https://dl.polyhaven.org/file/ph-assets/Textures/png/1k/asphalt_02/asphalt_02_nor_gl_1k.png
- **roughness**: https://dl.polyhaven.org/file/ph-assets/Textures/png/1k/asphalt_02/asphalt_02_rough_1k.png
- **ao**: https://dl.polyhaven.org/file/ph-assets/Textures/png/1k/asphalt_02/asphalt_02_ao_1k.png

### `concrete` — Concrete Floor Worn 001 (`concrete_floor_worn_001`)
- **diffuse**: https://dl.polyhaven.org/file/ph-assets/Textures/jpg/1k/concrete_floor_worn_001/concrete_floor_worn_001_diff_1k.jpg
- **normal**: https://dl.polyhaven.org/file/ph-assets/Textures/png/1k/concrete_floor_worn_001/concrete_floor_worn_001_nor_gl_1k.png
- **roughness**: https://dl.polyhaven.org/file/ph-assets/Textures/png/1k/concrete_floor_worn_001/concrete_floor_worn_001_rough_1k.png
- **ao**: https://dl.polyhaven.org/file/ph-assets/Textures/png/1k/concrete_floor_worn_001/concrete_floor_worn_001_ao_1k.png

### `brick` — Brick Wall 001 (`brick_wall_001`)
- **diffuse**: https://dl.polyhaven.org/file/ph-assets/Textures/jpg/1k/brick_wall_001/brick_wall_001_diffuse_1k.jpg
- **normal**: https://dl.polyhaven.org/file/ph-assets/Textures/png/1k/brick_wall_001/brick_wall_001_nor_gl_1k.png
- **roughness**: https://dl.polyhaven.org/file/ph-assets/Textures/png/1k/brick_wall_001/brick_wall_001_rough_1k.png
- **ao**: https://dl.polyhaven.org/file/ph-assets/Textures/png/1k/brick_wall_001/brick_wall_001_ao_1k.png

### `wood` — Wood Planks Dirt (`wood_planks_dirt`)
- **diffuse**: https://dl.polyhaven.org/file/ph-assets/Textures/jpg/1k/wood_planks_dirt/wood_planks_dirt_diff_1k.jpg
- **normal**: https://dl.polyhaven.org/file/ph-assets/Textures/png/1k/wood_planks_dirt/wood_planks_dirt_nor_gl_1k.png
- **roughness**: https://dl.polyhaven.org/file/ph-assets/Textures/png/1k/wood_planks_dirt/wood_planks_dirt_rough_1k.png
- **ao**: https://dl.polyhaven.org/file/ph-assets/Textures/png/1k/wood_planks_dirt/wood_planks_dirt_ao_1k.png

### `grass` — Sparse Grass (`sparse_grass`)
- **diffuse**: https://dl.polyhaven.org/file/ph-assets/Textures/jpg/1k/sparse_grass/sparse_grass_diff_1k.jpg
- **normal**: https://dl.polyhaven.org/file/ph-assets/Textures/png/1k/sparse_grass/sparse_grass_nor_gl_1k.png
- **roughness**: https://dl.polyhaven.org/file/ph-assets/Textures/png/1k/sparse_grass/sparse_grass_rough_1k.png
- **ao**: https://dl.polyhaven.org/file/ph-assets/Textures/png/1k/sparse_grass/sparse_grass_ao_1k.png

### `rust_metal` — Rust Coarse 01 (`rust_coarse_01`)
- **diffuse**: https://dl.polyhaven.org/file/ph-assets/Textures/jpg/1k/rust_coarse_01/rust_coarse_01_diff_1k.jpg
- **normal**: https://dl.polyhaven.org/file/ph-assets/Textures/png/1k/rust_coarse_01/rust_coarse_01_nor_gl_1k.png
- **roughness**: https://dl.polyhaven.org/file/ph-assets/Textures/png/1k/rust_coarse_01/rust_coarse_01_rough_1k.png
- **ao**: https://dl.polyhaven.org/file/ph-assets/Textures/png/1k/rust_coarse_01/rust_coarse_01_ao_1k.png

### `plaster` — Damaged Plaster (`damaged_plaster`)
- **diffuse**: https://dl.polyhaven.org/file/ph-assets/Textures/jpg/1k/damaged_plaster/damaged_plaster_diff_1k.jpg
- **normal**: https://dl.polyhaven.org/file/ph-assets/Textures/png/1k/damaged_plaster/damaged_plaster_nor_gl_1k.png
- **roughness**: https://dl.polyhaven.org/file/ph-assets/Textures/png/1k/damaged_plaster/damaged_plaster_rough_1k.png
- **ao**: https://dl.polyhaven.org/file/ph-assets/Textures/png/1k/damaged_plaster/damaged_plaster_ao_1k.png

### `roof` — Grey Roof Tiles (`grey_roof_tiles`)
- **diffuse**: https://dl.polyhaven.org/file/ph-assets/Textures/jpg/1k/grey_roof_tiles/grey_roof_tiles_diff_1k.jpg
- **normal**: https://dl.polyhaven.org/file/ph-assets/Textures/png/1k/grey_roof_tiles/grey_roof_tiles_nor_gl_1k.png
- **roughness**: https://dl.polyhaven.org/file/ph-assets/Textures/png/1k/grey_roof_tiles/grey_roof_tiles_rough_1k.png
- **ao**: https://dl.polyhaven.org/file/ph-assets/Textures/png/1k/grey_roof_tiles/grey_roof_tiles_ao_1k.png
