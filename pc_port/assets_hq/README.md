# HQ models (original work)

Models produced by `tools/itemgen` (inventory/pickup items, `UNQ*.glb`, `MAP_HIDE.glb`) and
`tools/monstergen` (`DOG`, `BIRD`, `CLD2`). Geometry and textures are procedural, made locally
from scratch; see `tools/itemgen/CREDITS.md` and `tools/monstergen/CREDITS.md`. No disc data,
no downloaded or third-party models are included.

Install (the game reads loose files from `gamedata/load/`):

    cp -R pc_port/assets_hq/ITEM/. pc_port/build/gamedata/load/ITEM/
    cp -R pc_port/assets_hq/CHARA/. pc_port/build/gamedata/load/CHARA/

Everything derived from the game disc (world GLBs from `tools/mapgen`, upscaled textures from
`tools/texgen`, HUD upscales from `tools/hud`) is NOT in the repository: generate it locally from
your own disc image with those tools. The `.glb` files are stored with Git LFS.
