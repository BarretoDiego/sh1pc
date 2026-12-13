# Texturas de interior por IA: template do próximo lote

Fluxo completo e regras do loader: `README.md`, seção **Interiores**. Resumo: inventário → folha 4×4 → IA → compor → instalar.

## 1. Folha de entrada

```sh
cd /Users/diegodacunha/Developer/personal/sh1pc
python3.14 -I pc_port/tools/texgen/interior_compose.py --make-sheet lote4
# ou escolhendo as páginas, 16, na ordem das células:
python3.14 -I pc_port/tools/texgen/interior_compose.py --make-sheet lote4 --pages ER_BUS3F.p04 ER_BUS3F.p03 ...
```

Escreve `pc_port/build/gamedata/hqtex/_interior_work/lote4.png` (1024×1024, 4×4 células de 256×256) e `lote4.json`. A saída lista página e retângulo de cada célula. Sem `--pages`, pega as 16 páginas de maior área desenhada ainda sem peça. A lista começa por `DRG04.p00` (descartada no lote anterior), `DRG02.p05`, `DRUG04.p00`, `DRG02.p03`, `DRUG03.p00`, `DRG01.p02`, `DRUG02.p05`, `HU00H.p00`, `DRG03.p00`, `ER_LAST2.p01`, `HUB2031.p00`, `DRG01.p03`, `HU3F031.p00`, `SU1FWW1.p00`, `DRG01.p09` e `SC1FSE2.p01`.

Sugestão: incluir as páginas do ônibus (`ER_BUS3F.p01`–`p05`, `ER_BUS2F.p00`, `ER_BUS1F.p00/p01/p04`, `ER_BUS4F.p00`). Elas aparecem logo no `-skiptogame` e permitem validar o desenho no jogo sem chegar a uma sala.

## 2. Prompt (imagem para imagem, anexar a folha)

> This image is a 4×4 grid of 16 independent texture swatches from a 1999 survival-horror game (dark, decayed interiors: wood, plaster, concrete, rusted metal, tiles, wallpaper). Restore EACH cell as a high-resolution photographic material, keeping the grid exactly 4×4 with the same cell boundaries and no gutters, borders, labels or text.
>
> For every cell keep: the same layout and composition (every line, seam, panel, plank, tile, brick, rivet, handle or stain stays where it is, the same count of tiles/planks/bricks), the same overall colour and brightness, and the same dark/light gradients and baked shadows. Do not move, add, remove or mirror features, do not swap cells, do not recenter, and do not make anything brighter, cleaner, more saturated or more "modern". Add only fine physical detail: grain, pores, cracks, peeling paint, grime, rust flecks, fabric weave. Pure black areas stay black. Flat lighting, no perspective, no vignette, no new light sources.
>
> Output: one square image, 4×4 grid, same proportions as the input.

## 3. Compor e revisar

Salvar a saída da IA em `_interior_work/` (ex.: `lote4-ai.png`) e rodar:

```sh
python3.14 -I pc_port/tools/texgen/interior_compose.py --sheet lote4:lote4.json:lote4.png:lote4-ai.png
```

- O script descarta sozinho célula cuja melhor correspondência não seja a própria ou com correlação abaixo de 0,6. Veja `status`/`reason` em `hqtex/interior/index.json`.
- Revisar `hqtex/interior/preview/<página>.png`. Uma célula que mudou layout passa a valer com `--reject <página> …`.
- Depois de aprovar, acrescentar a tupla do lote a `SHEETS` em `interior_compose.py`, para que ele entre nas próximas execuções sem `--sheet`.

## 4. Instalar no jogo

```sh
python3.14 -I pc_port/tools/texgen/interior_compose.py --uninstall   # se já houver instalação
python3.14 -I pc_port/tools/texgen/interior_compose.py --install
```

Reiniciar o jogo. No log `pc_port/build/SilentHill_*.log`:
- `[PIECES] gamedata/load/BG/<TIM>: N piece replacement(s)`: a pasta foi aceita (no carregamento da célula).
- `[PIECES] loaded …/<x0>_<y0>_<x1>_<y1>.pNN.png (WxH)`: a peça foi desenhada.
- `[PBR] … (WxH)`: os mapas `_n`/`_orm` foram lidos.
