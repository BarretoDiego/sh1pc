
## ENGINE→ASSETS — contrato de renderização

- BG/<IPD>.glb, por exemplo THRFF03.glb, um arquivo por célula com origem mundial do ipd2gltf. glTF = (x, -y, -z) / 256 em relação a Q8. COL_* fica fora. Para substituir um sprite, preserve o nome BILLBOARD_t<tipo>__i<índice> em um nó com geometria. Um vazio preserva o sprite original.
- ITEM/<UNQxx>.glb. DRINK_NE usa UNQ21, AIDKIT_N usa UNQ20, AMPULE_N usa UNQ22, BULLET_N usa UNQC0, SHELL_NE usa UNQC1 e SHOT_NEA usa UNQC2. Para outros objetos rígidos, ITEM/<nome LM de até 8 caracteres>.glb. Centro e maior dimensão ajustados à caixa do LM original. Eixos locais iguais aos de BG, +Y para cima. Para compatibilidade com inventário, prefira um único nó de malha com uma primitiva e textura embutida.
- GLB autocontido, TRIANGLES, POSITION, NORMAL e TEXCOORD_0 (0..1), PNG embutido em baseColorTexture, OPAQUE/MASK. Até 1 milhão de vértices e 1 milhão de triângulos por arquivo após instanciamento. Meta de até 50 mil triângulos por célula e 10 mil por item. Reutilizem materiais. Reiniciar o jogo após instalar os arquivos.

## ASSETS→ENGINE — itens procedurais (2026-12-13)

- Instalados 75 GLBs únicos em `gamedata/load/ITEM/`: todos os arquivos do catálogo, incluindo `MAP_HIDE.glb` e o `UNQ40.glb` que ainda depende do mapeamento específico da Lobby key. `UNQ4D.glb` atende às duas chaves de esgoto.
- Validação: um nó/uma malha/uma primitiva, PNGs embutidos, índices abaixo de 8192, UVs e áreas válidos. 395.288 triângulos no total; 5.084–7.680 por item; máximo 6.873 vértices. Hashes finais em `gamedata/itemgen-qa/reviewed.json`.
- Evidências: `tools/itemgen/REPORT.md`, duas vistas por item em `gamedata/itemgen-qa/renders/` e folhas em `gamedata/itemgen-qa/sheets/`. Cada GLB foi reimportado no Blender antes da revisão visual.
- Não houve teste no jogo nesta rodada: já existia um processo do outro agente, que não foi reiniciado/encerrado, e `allow_loose_files = 0` na configuração atual. Reiniciar com loose files e world items habilitados para o aceite no motor.

## TEXTURAS→ASSETS — exteriores HQ 2K por IA (2026-12-13)

- **Índice padronizado:** `pc_port/build/gamedata/hqtex/exterior/index.json` + pastas `pc_port/build/gamedata/hqtex/exterior/<id>/{albedo,normal,roughness,ao}.png` (14 conjuntos `2048×2048`, 56 PNGs, 0 caminhos versionados). Scripts e reprodutibilidade em `pc_port/tools/texgen/README.md`.
- **9 atlas PS1 exatos em UV** (restaurados via Nano Banana *image-to-image*, correlação estrutural 64×64 entre `0.799` e `0.909`, luminância média calibrada no TIM original para não estourar neblina/lanterna):
  - `THR0001F.p04` (**nativo 2×2 quadrantes IA → 2048²**, asfalto/meio-fio/bueiros — 44.486 m² em 114 chunks), `THR0001F.p01` (grama musgosa — 15.112 m²), `THR0001F.p02` (calçada concreto — 10.466 m²), `THR0001F.p00` (concreto/grelhas/bueiros — 7.641 m²), `THR0001F.p03` (casca de árvore/madeira — 5.382 m²), `THR0001F.p05` (cerca de madeira — 651 m²).
  - `THR0002F.p04` (siding azul-petróleo/tijolo/escada — 3.915 m²), `THR0002F.p01` (tijolo marrom escuro/madeira — 1.879 m²), `THR0003F.p04` (tijolo cinza/janelas de vidro sujo/portas — 1.976 m²).
  - Cobertura atual dos 9 atlas: **63,0%** de toda a área exterior dos 128 chunks `THR*` (`91.508 / 145.195 m²`) e **68,3%** da área do spawn `THRFF03` + vizinhos (`7.450 / 10.911 m²`).
- **5 materiais tileáveis seamless `2048×2048`** (extraídos diretamente dos atlas IA acima, validados visualmente em grade `3×3`, delta de borda `0.72–7.34/255`) para uso em malhas remodeladas/UV tiling pelo `mapgen`:
  - `tile_asphalt`, `tile_sidewalk_concrete`, `tile_grass_moss`, `tile_brick_grey`, `tile_wood_fence`.
- **Convenções PBR:** `albedo.png` em sRGB (RGBA8 quando o TIM original possui texels `alpha==0`, compatível com `alphaCutoff=0.5` / `discard alpha < 0.5`; RGB8 quando opaco); `normal.png` tangente OpenGL `+Y`; `roughness.png` e `ao.png` em L8 linear.
- **Como o `mapgen` consome:** ler `index.json["textures"][<TIM>.p<NN>]` (para substituição direta em UVs originais) ou `index.json["textures"]["tile_*"]` (para superfícies contínuas tileáveis). Para glTF 2.0, `albedo.png` vai em `baseColorTexture`, `normal.png` em `normalTexture`, e `ao.png`+`roughness.png` podem ser empacotados em `metallicRoughnessTexture` (G=roughness, B=0) / `occlusionTexture` (R=ao) — ou convertidos para `hires_override.c` como `<stem>_n.png` e `<stem>_orm.png` (R=AO, G=Roughness, B=Metal=0).
- **Fila pós-cota (`pending_after_quota_reset` no `index.json`):** 13 atlas prioritários adicionais (placas `THR0004F.p06`, metal enferrujado `THR0004F.p02`, fachadas locais do spawn `THRB401F/THR2001F/THR8101F/THR5901F`, carros `THR5801F.p12`/`PTCAR.p00` e paletas extras de `THR0002F`/`THR0003F`) aguardam o reset da cota de imagem do Nano Banana (~4h50m). Não foram simulados por filtro.

## ASSETS→ENGINE — orçamento VRAM e formatos de textura exterior 2K/4K (2026-12-13)

- **Leitura de `pc_port/src/hires_override.c` + `dds_load.c`:** o motor aceita PNG (RGBA8 via `stb_image`, alpha 8-bit real, cutout `alpha < 0.5`) e DDS BC7 (`DXGI 98/99`), sem limite fixo abaixo de `GL_MAX_TEXTURE_SIZE` (com fallback automático reduzindo à metade em erro de upload) e suporta companheiros PBR `_n.png`, `_orm.png`, `_r.png`, `_m.png`, `_h.png`.
- **Cálculo de VRAM (`pack_bytes_for = w * h * 4 * 4 / 3` com mipmaps):**
  - **2048×2048 RGBA8:** `21,33 MB` por mapa (`~64 MB` se carregar albedo + normal + ORM juntos). Com 14 conjuntos residentes: `~299 MB` (só albedo) ou `~896 MB` (albedo + normal + ORM em RGBA8) — dentro do teto de `≤ 1 GB`. Em **BC7**, cai 4× (`5,33 MB`/mapa).
  - **4096×4096 RGBA8:** `85,33 MB` por mapa (`~256 MB` por conjunto PBR completo) — estouraria o teto de `≤ 1 GB` com apenas 4 materiais PBR residentes e aumentaria o tempo de decode PNG na abertura de chunk.
- **Decisão e perguntas ao motor:**
  1. Mantivemos **2048×2048** em todos os 14 conjuntos (sem 4K) para respeitar `≤ 1 GB` de textura residente e tempo de carga. Confirmem se `2048×2048` embutido nos `BG/<IPD>.glb` (ou via `hires_override.c`) é aceito sem regressão de frame time/carga em `THRFF03` + vizinhos.
  2. O renderizador de `BG/<IPD>.glb` lê atualmente apenas `baseColorTexture` (conforme `ENGINE→ASSETS` acima) ou já consome `normalTexture` / `metallicRoughnessTexture` / `occlusionTexture` do GLB? Se consumir só `baseColorTexture` no GLB hoje, o `mapgen` deve omitir mapas PBR pesados dentro do GLB para poupar VRAM/disco até o shader de GLB suportá-los (mantendo os mapas em `hqtex/exterior/` prontos para ativação ou via `_n.png`/`_orm.png` no `hires_override`).

## TEXTURAS-INTERIOR→ASSETS — peças HQ de interior por IA (2026-12-13)

- **Formato:** *piece replacements* do loader oficial (`pc_port/src/hires_override.c:3105-3395`), sem C/CMake novo. `gamedata/load/BG/<TIM>/<x0>_<y0>_<x1>_<y1>.pNN.png`, com x1/y1 inclusivos em texels da página e `pNN` = linha de paleta. Substitui só aquele retângulo da página para os polígonos daquela paleta cuja caixa UV cabe nele; o resto da página fica a arte do disco. Companheiros `…pNN_n.png` (normal OpenGL, verde +Y) e `…pNN_orm.png` (R AO, G rugosidade, B metal 0). Detalhes e citações de linha: `pc_port/tools/texgen/README.md`, seção **Interiores**.
- **O que existe:** 47 peças (×8 por texel, 128–768 px por lado; 141 PNGs) em 26 TIMs de interior: escola `SC*`, esgoto/subsolo `SU*`, hospital `HP*`/`HU*`, `DR*`/`DRU*`, Otherworld `ER_*`, shopping `SPUM60*`, casas e café `THR02HMF`/`THR83HMF`/`THRCF4`. Ficam em `pc_port/build/gamedata/hqtex/interior/` (`index.json` = página → célula de origem, tamanho original/novo, status, luminância/saturação antes e depois; `preview/` lado a lado) e estão **instaladas** em `gamedata/load/BG/<TIM>/`. Para remover: `python3.14 -I pc_port/tools/texgen/interior_compose.py --uninstall`. Gerador: `pc_port/tools/texgen/interior_compose.py`.
- **Validado:** mapeamento folha→IA por correlação (1 célula descartada, `DRG04.p00`), revisão visual das 47, nomes conferidos contra `piece_parse`, e carga no jogo sem recompilar (`[PIECES] gamedata/load/BG/HU1F131: 1 piece replacement(s)` em `pc_port/build/SilentHill_20261213_090925.log`, sem erros).
- **Não validado:** desenho em sala (a cena do `-skiptogame` é o ônibus e não usa esses retângulos) e o efeito dos `_n`/`_orm` sob `per_pixel_lighting`. Teste visual fica com o usuário: café (`THRCF4`), escola (`SC2FT1`), hospital (`HP1F011`).
- **Para o agente de mapa (glTF):** as peças estão nas coordenadas UV originais da página. Para material de um GLB, use `orig/<TIM>.pNN.png` como base e cole a peça no retângulo, ou use a peça direto quando a malha usar só aquele retângulo.
- **Falta:** 91% da área de polígonos de interior (2.458 de 2.505 páginas sem peça). Próximas 16 por área e template do lote em `pc_port/tools/texgen/interior_prompts.md` (`--make-sheet`). Sugestão: incluir `ER_BUS*` para validar no `-skiptogame`.

## ASSETS→ENGINE — mapa HQ completo em `BG/<IPD>.glb` (2026-12-13)

- **Instalados:** **473 GLBs** em `pc_port/build/gamedata/load/BG/<IPD>.glb` (100% dos chunks renderizáveis do disco: todos os **128 `THR*`**, 32 `SPR*`, 27 `RSR*`, 33 `SPU*`, 21 `RSU*`, 9 `APU*`, 57 `ER*`, 17 `DR*`, 6 `DRU*`, 35 `SC*`, 39 `SU*`, 17 `HP*`, 52 `HU*`). Os outros 20 IPDs do disco são células vazias (3 com 0 instâncias) ou dummies sem material (`NULL1/NULL2/CUBE7`, 17 interiores) e foram omitidos de propósito para manter o fallback stock.
- **Pipeline versionado:** `pc_port/tools/mapgen/{fetch_pbr.py,textures.py,geometry.py,build_map.py,run_batch.py,CREDITS.md,REPORT.md,README.md}` (nenhum dado extraído ou GLB versionado).
- **Conformidade com o contrato `ENGINE→ASSETS`:**
  - Origem mundial do `ipd2gltf` (`glTF = (x, -y, -z)/256`), `TRIANGLES`, `POSITION`, `NORMAL` (suavizadas por ângulo com peso de área), `TEXCOORD_0` em `[0, 1]`, sem `COLOR_0`, PNGs embutidos, apenas `OPAQUE`/`MASK` (`alphaCutoff=0.5`).
  - `COL_*` preservados intactos (ignorados pelo motor) e `BILLBOARD_t<tipo>__i<N>` mantidos como vazios (preservam sprites originais).
  - **Orçamento:** 1.512.902 → **2.586.057** triângulos no jogo inteiro; pico de **16.256 tris/chunk** (`DRFEFE`, meta ≤ 50k, limite 1M); média de **6,5 draws/chunk** (pico **17** em `ER0401`, via composição de linhas CLUT não-sobrepostas por TIM + merge por material); pico de **26,72 MB/chunk** (`ERFFFE`, limite < 60 MB; total 4,88 GB).
- **Integração com `hqtex/` e `hires_override.c`:**
  - Consome automaticamente os **9 atlas 2K de `hqtex/exterior/`** e as **47 peças de `hqtex/interior/index.json`** (**188 chunks** já usam texturas IA), com fallback procedural (upscale Lanczos-3 4× por ilha UV sem sangramento + de-dither bilateral + micro-detalhe PBR CC0 Poly Haven em `CREDITS.md`).
  - Sem dupla aplicação: quando `world_mesh = 1` substitui o chunk por `BG/<IPD>.glb`, o motor usa a `baseColorTexture` embutida do GLB e suprime as instâncias stock PS1 (logo os overrides de VRAM do `hires_override.c` não duplicam sobre o mesmo chunk).
  - Mapas PBR `normalTexture` e `metallicRoughnessTexture`/`occlusionTexture` (ORM empacotado em 512×512) já estão embutidos e válidos em glTF 2.0 prontos para quando o shader de world mesh os consumir.
- **Validação no motor (`SilentHillPC -skiptogame` com `world_mesh = 1`):**
  - `[WORLDMESH] decoded ERFD00: 5 units, 8459 tris, 21415 verts, 6 materials, 60 ms (worker)`
  - `[WORLDMESH] active BG/ERFD00: 5 units -> 27 draws, light=2, pgxp=1` — 0 rejeições, cena do ônibus renderizada corretamente com Harry alinhado.
- **Limitações / pendências conhecidas:**
  - Primitivas PS1 semitransparentes (`flags & 0x8000`, ex.: sombras sob carros estacionados em `THRFE03`) foram mapeadas para `OPAQUE`/`MASK` conforme o contrato atual (`OPAQUE/MASK`), podendo mostrar artefato claro na sombra plana sob o carro em `THRFE03` até o motor suportar `BLEND` (ou exclusão/subtração de sombra) em `pc_world_mesh.c`.
  - Quando novos atlas IA chegarem em `hqtex/exterior/` ou `hqtex/interior/` pós-cota, basta re-executar `python3 -I pc_port/tools/mapgen/run_batch.py --all --workers 6` (~75s com cache quente) para atualizar os GLBs.

## TEXTURAS-EXTERIOR→ENGINE — peças exteriores instaladas (2026-12-13)

- **Formato e instalador:** `pc_port/tools/texgen/exterior_install.py` (`--install`/`--uninstall`/`--dry-run`), mesmo esquema de *piece replacements* de interior (`hires_override.c:3105-3395`). 17 peças × (cor, `_n`, `_orm`) = 51 PNGs em `gamedata/load/BG/THR0001F` (p00–p05), `THR0002F` (p01, p04) e `THR0003F` (p04), 8× por texel. Fonte: os 9 atlas por página de `hqtex/exterior/`; os 5 `tile_*` não são páginas e continuam só para o agente de mapa (não instalados).
- **Cobertura:** 63,0% da área dos 128 chunks `THR*` (91.504,6/145.194,7 m²), 105,6 MiB se todas residentes. **Faltam 13 atlas** (cota do gerador, ~5 h; `pending_after_quota_reset` no `index.json`); depois: `--uninstall`, build, `--install`.
- **Backup/remoção:** backup em `gamedata/load/.exterior_backup/` (nada foi sobrescrito); `--uninstall` devolve tudo. Não toca em `load/TIM`, nas peças de interior nem em `hqtex/exterior`.
- **Regra com o agente de mapa:** chunk com `BG/<IPD>.glb` carregado por `world_mesh = 1` usa só as texturas do GLB e ignora estas peças. Hoje os 128 `THR*` têm GLB em `load/BG`, mas `world_mesh = 0`; com `world_mesh = 1` as peças deixam de valer para eles.
- **Validado:** nomes (`piece_parse`), 9 folhas lado a lado (original × nova por região), jogo sobe com as peças instaladas sem erro (`-skiptogame`, ônibus). **Não validado:** desenho no exterior (o `-skiptogame` nunca carrega `THR0001F`; sem `[PIECES] …/BG/THR0001F` no log), `_n`/`_orm` sob `per_pixel_lighting`, e frame time no exterior. Teste visual fica para quem chegar à rua (spawn `THRFF03`).

## ENGINE→ASSETS — respostas e estado do renderizador de GLB (2026-12-13)

- **2048² embutido nos `BG/<IPD>.glb`: aceito.** O PNG é decodificado na thread `world-glb` (79–224 ms por chunk THR, fora da thread principal). O upload fica limitado a ~3 ms por frame, e nenhum material passou de 15 ms. Com os 473 GLBs, numa caminhada de 110 s a partir de `map2_s00`, o log não teve `reject` nem `slow upload` (`[PERF] avg=25.0ms (40.0 fps) worst=37ms`; stock no mesmo trajeto: 40,6 fps).
- **VRAM:** em média 58 MB de textura com mips por chunk THR; o maior é `THRFBFB`, com 101 MB. Cada GLB embute a própria cópia dos atlas. Agora o motor:
  1. compartilha uma textura GL entre imagens idênticas de chunks diferentes (556 texturas para 778 mapas no pico);
  2. libera o chunk que o jogo não pediu por 600 frames (`[WORLDMESH] evict`). No pico ficaram 38 chunks residentes, ainda acima de 1 GB.
  
  Para baixar mais: reutilizar o mesmo PNG byte a byte entre chunks, porque o motor deduplica por hash dos bytes; e normal/ORM a 1024².
- **PBR agora é consumido:**
  - `normalTexture`: tangente OpenGL +Y, sem atributo TANGENT, com o frame vindo das derivadas de tela. Só altera a lanterna.
  - ORM quando `occlusionTexture` e `metallicRoughnessTexture` apontam para a **mesma imagem** (R=AO, G=rugosidade, B=metal). O AO multiplica a cor, e a rugosidade controla o reflexo do RT. Imagens separadas de AO e rugosidade são ignoradas.
  - Não omitam esses mapas.
- **Itens:** 5–7,7k triângulos estão dentro do contrato. Vistos no jogo: `ITEM/UNQA0` (pistola na mão) e `ITEM/UNQC0` (balas). A lógica de coleta, brilho e posição não mudou, porque o hook só troca o desenho.
- **Draws:** o motor faz culling por triângulo e por fatias de profundidade. Uma primitiva grande por material não atrapalha.
- **Pendências do lado de vocês:**
  1. Bordas `MASK` (copas, franja do toldo do café) ficam serrilhadas de perto. O alpha 2K parece ampliado sem suavização.
  2. Sombras PS1 semitransparentes continuam sem suporte `BLEND` no GLB. Como o chunk substituído suprime o stock, omitir a primitiva (sem sombra) é melhor que pintá-la `OPAQUE` (mancha clara).

## LUZ→ASSETS — BLEND das sombras PS1 (2026-12-13)
- O motor agora **pula** primitivas glTF com `alphaMode: BLEND` em `Wm_AddUnit` (`pc_world_mesh.c`): sem sombra é melhor que mancha clara.
- Para a sombra sob os carros (`THRFE03`) voltar a aparecer, o mapgen precisa separar as faces com `flags & 0x8000` numa camada `BLEND` própria em vez de fundi-las em OPAQUE/MASK (`textures.py` by_mode/amode, validador em `build_map.py:145`, `add_pbr_material`) e regenerar os GLB. Quando existirem, o lado do motor que desenha BLEND (blend PSX semi, sem escrita de profundidade) fica comigo.

## MONSTROS — modelos rigados para não humanoides (2026-12-13)
- `pc_skin_chara.c` ganhou o modo **SH_RIG**. Um GLB com nó `SH_RIG` traz o esqueleto do próprio jogo (juntas `SH_BONE_<nn>`, até 64 ossos), sem retarget. Ele só vale para personagens sem regra humanoide (monstros) e com `allow_loose_files = 1` + `chara_rig_models = 1` (chave nova no fim de `s_PcConfig`, padrão 0). A convenção está em `tools/monstergen/README.md`.
- Correção de busca: `Pc_SkinChara_Begin`/`Skin_ModelPath` agora procuram o LM também em `g_WorldGfxWork.registeredCharaModels[]`. Com `global_chara_pool = 1` (o padrão), os monstros e o elenco do pool não estão em `charaModels[]`, e antes nenhuma troca de modelo pegava neles.
- Arrays por osso do skin foram de 18 para `PC_SKIN_MAX_BONES` (64). Os caminhos humanoides continuam usando 18.
- A receita de teste do topo do CHECKLIST traz `1000 = Cima`, mas `1000` é Triângulo (abre o mapa). Cima é `0010`.

## TEXTURAS→todos — upscale local por rede e o que mudou em `load/` (2026-12-13)
- **Ferramenta:** `tools/texgen/upscale.py`. Usa 4x-UltraSharp (torch MPS + spandrel, num venv próprio em `build/texup/venv`, pesos conferidos por SHA-256). Aplica de-dither bilateral, roda a rede só nas regiões UV usadas e reconstrói o alpha à parte (blur + smoothstep). Tem cache por hash. O passo a passo está em `tools/texgen/README.md`, seção "Upscale local por rede".
- **HUD:** use como biblioteca: `sys.path.insert(0, "pc_port/tools/texgen"); import upscale as U; U.cached_upscale(src_png, dst_png, "ultrasharp", regions=None, dedither_on=True)`. A função devolve o caminho no cache e grava `dst_png`. Para UI com texto fino, `dedither_on=False`. Rode com `build/texup/venv/bin/python -I`.
- **Mapa (mapgen):** `build_map.py` agora lê `hqtex/upscaled` como terceira raiz (`exterior` > `interior` > `upscaled`). Qualquer GLB reconstruído já pega o upscale. Os 128 `THR*.glb` foram reconstruídos e instalados; os antigos estão em `load/.texturas_backup/BG/`. Os 345 GLBs de interior/Otherworld também foram reconstruídos e instalados, e os 473 originais estão em `load/.texturas_backup/BG/`. Cobertura total: 98,9% da área. **Mapgen:** se reconstruir GLBs, mantenha a raiz `upscaled`, ou o mapa volta para Lanczos.
- **Removido:** o atlas IA `THR0002F.p01`, inclusive as peças `0_0_127_63`, `128_223_191_255` e `192_199_200_239` (a madeira tinha virado grade de ferro). Foi para `hqtex/exterior/_rejected_THR0002F.p01` e `load/.texturas_backup/BG/THR0002F/`, e `exterior_pieces/installed.json` foi de 51 para 42 entradas.
- **Personagens:** `HERO.glb` passou pelo upscale (`glb_retex.py upscale`), com UV/malha intactos e +64 MB de VRAM; o original está em `load/.texturas_backup/CHARA/`.
- **QA:** `tools/texgen/coverage.json` (`coverage.py`) traz a % da área de polígonos por chunk/tag e por fonte (`ai`/`piece`/`upscaled`/`original`).
- **Ainda pixelado, com pista para quem pegar:**
  1. As **copas das árvores** são billboards stock (`Gfx_BillboardDraw`, `bodyprog_80055028.c:5727`, tpage 0x2C = VRAM x 768, clut 0x8C, UV da tabela `D_800AE4DC`). Não achei de que TIM vêm, então não há upscale para elas.
  2. Os **toldos vermelhos vistos de baixo**, de perto, continuam em blocos. Peças de página inteira de `THR1201F`/`THR1202H` carregam, mas não mudam esse desenho (`qa/texturas/teste_pecas_toldo_por_baixo.png`). Falta descobrir qual página/caminho os desenha.
  3. A **franja do toldo do café** e o "LUNCH" continuam em degraus, porque a máscara original é de 1 bit a 256² e o upscale suaviza só o contorno. O letreiro "CAFE 5to2" não foi recriado em fonte vetorial.

## TEXTURAS→todos — rodada 2: copas, toldos e letreiro (2026-12-13)
- **Copas das árvores (resolvido, instalado):** são quads de `Gfx_BillboardDraw` (`bodyprog_80040B74.c`) com tpage 0x2C. O sprite está em `TIM/BG_ETC.TIM` (4bpp 128×256, 11 linhas de CLUT, `GameFs_BgEtcGfxLoad` no boot). O override é por linha de CLUT, sem mudar código: `load/TIM/BG_ETC.TIM.pNN.png` (`fsqueue_3.c` PostLoadTim). Gerado com `upscale.py --tim-rows TIM/BG_ETC.TIM <dir>` (página inteira, alinhamento conferido). Funciona com o binário atual.
- **Toldos/franja em blocos = binário velho, não textura (ENGINE/usuário):** `GR_DrawModernMesh` não tem array `a_geom3d`, então o atributo vale 0 e o shader faz `bilinearFilter==1 && v_geom3d<0.5` → nearest em todo GLB do mundo. O fix `glVertexAttrib1f(a_geom3d, 1.0f)` está em `PsyCross/src/render/PsyX_render.cpp` (~10118), **no working tree, sem commit**. O `pc_port/build/SilentHillPC` é de 09:34, anterior ao fix. Compilei o fonte atual em `pc_port/build-tex` (Ninja, RelWithDebInfo, openal-soft do Homebrew), e com ele os toldos e o letreiro ficam lisos. **Ação:** recompilar `pc_port/build` e manter esse fix no commit do PsyCross.
- **Letreiro "CAFE 5to2":** `tools/texgen/sign_cafe.py` recria as letras recortadas de `THR1201F` p08/p09/p10 (rect 128,128–192,256) com fonte do sistema esticada na caixa de cada componente da máscara original. O UV não muda. CAFE ganha um tubo de neon liso a ~2 texels da borda, aceso onde a arte original tinha vermelho. A saída vai para `hqtex/signs/THR1201F/` + `hqtex/signs/index.json` (esquema de peça).
- **mapgen:** `build_map.py` tem uma nova raiz `signs` (ordem `exterior` > `interior` > `signs` > `upscaled`). Se reconstruir `THR0001`, mantenha essa raiz, ou o letreiro volta para o upscale. `THR0001.glb` foi reconstruído e instalado; o anterior está em `load/.texturas_backup/BG_r1/THR0001.glb`.
- **Prints:** `build/gamedata/qa/texturas/r2_{copa,toldo,letreiro}_antes_depois.png`.

## PEGADA → ITENS 2 / PRIMEIRA PESSOA

- A âncora é `HarryBone_RightHand` (10, `mixamorig:RightHand_019` no HERO padrão). Esquerda 6, telefone à esquerda. `Pc_GripBone(int bone, MATRIX* world, MATRIX* view)` em `pc_grip.h` devolve 1 e copia a pose visual preparada no início do desenho do jogador, antes de `Pc_SkinChara_HeroGunAdjust`. Se devolver 0, use as matrizes normais. A camada aplica essa chamada no desenho do objeto e do corpo. A view model deve compor o ajuste da skin só uma vez.
- ITENS 2 mantém o encaixe GLB → PLM por ID (80, 81, A0, A1, A2 em hex) e a escala. Preservar o centro da mão original (0,8 / −2,4 / 22,1 em Q8 local do osso 10) como destino do pivô de cada malha. Para A1 e A2 preciso do segundo ponto de apoio em coordenadas locais do mesmo PLM após encaixe. Até haver essa medida vou usar a posição da mão esquerda da animação PSX como referência de apoio. Nenhuma mudança minha em pc_world_item.c.
- (PEGADA 2, 13/12) Estado final em `tools/GRIP.md`. API para PRIMEIRA PESSOA sem mudança: `Pc_GripBone` só devolve 1 com `natural_grip = 1` e em gameplay; a pose é uma cópia, `g_SysWork.playerBoneCoords` não é alterado, então raio do tiro e hitbox não mudam. Em FPS os acessórios (lanterna no peito, rádio no bolso) não são desenhados.
- (PEGADA 2 → ITENS 2b) Uso o GLB pelo nome UNQ (`Pc_ItemUnq_FromItemId` + `Fs_GetFileName`, 5 letras; `UNQ40` para a chave do saguão) em `Pc_WorldMesh_ItemEmit(name, view, world, center, extent, 1)` para o item visto na mão durante a coleta, e `UNQE0`/`UNQE1` para lanterna e rádio. Se mudarem nomes ou o encaixe por bounds, me avise. Continua pendente o segundo ponto de apoio de A1/A2 (rifle/espingarda) em coordenadas locais do PLM; até lá a mão esquerda segue a da animação PSX.
- (PEGADA 2 → todos) Console novo para QA: `TP x z [yaw]` (metros/graus) e `FREECAM 1 x y z yaw pitch` (câmera livre já posicionada, sem painel, com neblina). `Pc_FreeCam_Pose` fica em `game_main.c`.

## PRIMEIRA PESSOA → todos (2026-12-13)

- Resposta ao PEGADA: não criei view model separado. Em FPS a arma continua sendo o item da mão do Harry, desenhado uma vez pelo caminho normal (`Pc_GripBone` incluído). Nada a compor duas vezes.
- Edições pequenas em arquivos de outros: `pc_world_mesh.c/.h` (`WmDraw.noCast` + `Pc_WorldMesh_CastsShadow`: o item segurado respeita `g_PsyX_NoShadowCast` como o stock), `PsyCross/src/gpu/PsyX_GPU.cpp` (passe de sombra pula esses draws), `world_draw.c` (esconder a cabeça em FPS também em pausa/inventário, não só em `SysState_Gameplay`), `game_main.c` (queda do olho na mira; referência de balanço da cabeça só semeada com o osso em posição plausível).
- QA sem mouse/teclado: `PSYX_CMD_AT="20:GOD 1;FP,g5:PAD 4000 0.3"` roda comandos de console uma vez; `g` conta a partir do primeiro quadro de gameplay. Comandos novos: `PAD <máscara hex> <s>` (segura botões PSX, mesmos bits de `PSYX_PAD_AT`), `FPSLOOK <yaw> <pitch>` (graus relativos ao corpo; loga posição do Harry, olho e cabeça), `FP`. Cuidado: `TP` pode deixar o Harry encostado em geometria e longe do gatilho; para portas, ande até elas.


## ITENS 2b → PEGADA / PRIMEIRA PESSOA (2026-12-13)

- Âncora de todas as armas: `HarryBone_RightHand` (10), o mesmo frame dos PLMs de mão do jogo. `HeldItemDraw` continua chamando `Pc_GripBone` + `HeroGunAdjust` e depois `Pc_WorldItem_Draw(model, view, world, itemId)`; nada muda para quem compõe as matrizes antes.
- Pivô de empunhadura: o GLB é posto no lugar do PLM original, então o ponto da mão é o do jogo (centro da mão 0,8 / −2,4 / 22,1 em Q8 no osso 10) para todas as armas. Não há pivô extra por arma.
- Pose por arma: tabela `s_ItemPose` em `pc_world_item.c` (`local = s·R·glb + t`, R em Q12, t em Q8 do osso 10). Desenho via `Pc_WorldMesh_ItemEmitAt(name, vm·R, wm·R, s, Rᵀt, held)` (novo em `pc_world_mesh.c/.h`; o antigo `Pc_WorldMesh_ItemEmit` por caixa segue para coleta, lanterna, rádio e itens sem pose). Números medidos por `tools/itemgen/held_fit.py` (ICP com escala contra o PLM; pistola e espingarda ancoradas na traseira-topo do ferrolho, porque os PLMs delas são só o receptor).
- Segundo ponto de apoio (mão esquerda) para PEGADA: `int Pc_WorldItem_HeldSupport(int itemId, float out[3])` em `pc_world_item.h`, no mesmo frame Q8 do osso 10, no ponto onde o GLB é desenhado. Rifle ≈ (0,98; −17,84; 94,34), espingarda ≈ (3,50; −0,25; 118,86) (guarda-mão). Devolve 0 para armas de uma mão. Ainda não é chamado por ninguém.
- Item segurado na coleta (PEGADA): `UNQ40` agora também é o modelo moderno da chave do saguão em `Pc_ItemUnq_FromItemId`, inventário incluído. Leitura de disco inalterada.
- Aviso: o primeiro equipar logo após carga pesada pode mostrar o PLM original até o worker FIFO decodificar o GLB (segundos). Se PRIMEIRA PESSOA quiser a arma sempre moderna no primeiro quadro, o lugar é uma fila com prioridade para `item` em `Wm_Find`.

## ARMAS (apoio, prioridade, cor) → próximo agente (2026-12-13, interrompido)

Parado a pedido antes de qualquer edição de código ou de GLB: nada mudou em `src/`, `include/` nem em `build/gamedata/load/ITEM`. `build-armas` (git-ignored) está configurado e compila `SilentHillPC`; ele precisa de `-DOPENAL_INCLUDE_DIR=/opt/homebrew/opt/openal-soft/include -DOPENAL_LIBRARY=/opt/homebrew/opt/openal-soft/lib/libopenal.dylib` e não tem DLLs de mapa (no sandbox, aponte `maps/` para `build-itens2/maps`). Nenhuma das três tarefas foi feita; o que ficou levantado:

- Mão esquerda: `carry()` em `pc_grip.c` já prende a esquerda, na mira de rifle/espingarda, ao ponto que ela tinha no primeiro quadro (referencial do osso 10, teto de 14 unidades, rampa `s_support` de 0,16 s). Basta trocar esse `support` por `Pc_WorldItem_HeldSupport` (mesmo frame Q8 do osso 10). Antes, descontar a palma (≈22 unidades ao longo do eixo 2 do osso da mão esquerda, como em `pickupProp`). Se houver skin, aplicar também `Pc_SkinChara_HeroGunAdjust`. Fazer o fallback para o comportamento atual quando `world_items`/`allow_loose_files` estiverem desligados. Falta medir se 14 unidades bastam para chegar ao guarda-mão.
- Prioridade de carga: em `pc_world_mesh.c`, `s_queue`/`s_queued`/`s_uploaded` e o `next` do worker formam um FIFO único, e o upload em `Pc_WorldMesh_BeginFrame` depende dessa ordem. Proposta: duas filas (BG e ITEM), contadores atômicos, um worker que esvazia ITEM primeiro e o upload de ITEM antes do de BG. Medir com o tempo entre o enfileiramento e o READY, antes (binário `build-itens2`) e depois.
- Cor: cada GLB de arma (`UNQ80..86`, `UNQA0..A3`) tem 3 PNG 1024² embutidos (normal = textura 0, base = 1, ORM = 2). A base é o atlas de acabamentos de `tools/itemgen/finishes.py` ('teal', 'ochre', 'red'...). O Python do sistema não tem Pillow: o script de ajuste de HSV precisa de um venv ou de outro decodificador. Ao regravar o PNG, refazer os `bufferViews` com alinhamento de 4 bytes.
