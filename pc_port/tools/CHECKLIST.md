# Checklist — Silent Hill PC, versão "ultra polida"

Fonte única do que está feito, em andamento e pendente. Cada agente edita **só a sua seção** (edits pequenos e únicos) e mexe no estado das linhas dele. Coordenação técnica entre agentes continua em `HANDOFF.md`.

Legenda: ✅ feito e verificado · 🟡 feito mas com limitação conhecida · 🔧 em andamento · ⬜ pendente · ❓ a descobrir durante o desenvolvimento

Regras que valem para todo mundo:
- Nada extraído do disco, nem GLB/textura gerada, entra em caminho versionado. Tudo vive em `pc_port/build/gamedata/` (ignorado pelo git) ou em scratch.
- Nenhum commit sem o usuário pedir.
- Log com `SH_DBG(...)`, nunca `fprintf(stderr, ...)`. Config nova entra no FIM de `s_PcConfig`. `pc_config.c` é lido/escrito com `latin-1` e `grep -a`.
- Cada agente compila no próprio diretório de build (`pc_port/build-<nome>`) e roda num sandbox com symlinks (receita em "Como testar" abaixo). Nunca compile em `pc_port/build` e nunca mate processo do jogo que não seja seu.
- Captura de tela: só a janela do jogo, filtrando pelo PID do seu processo (`kCGWindowOwnerPID`), com `screencapture -x -o -l<id>`. Nunca a tela inteira.
- Meta: o que está na tela precisa parecer bom de verdade. Se não ficou bom, a linha fica 🟡/⬜ e o motivo vai no texto. Não marcar ✅ sem print que prove.

## Como testar (receita)

```
cd pc_port/build && S=qa-<nome> && mkdir -p $S
for f in * .[!.]*; do case "$f" in qa-*|engine-qa|config.cfg|SilentHill_*.log|*.png|*.bmp) continue;; esac; ln -s "$PWD/$f" "$S/$f"; done
cp config.cfg $S/config.cfg        # ajuste `map = mapX_sYY` no sandbox para cair direto no mapa
cd $S && PSYX_PAD_AT="8-8.3:4008,11-11.3:4008,28-45:1000" ./SilentHillPC -skiptogame
```
`PSYX_PAD_AT` = `segundo_ini-segundo_fim:máscara_hex_dos_botões_PSX` (4000 = X/Cross, 0008 = Start, 0010 = Cima (1000 é Triângulo e abre o mapa)). Log em `SilentHill_<data>.log`.
Mapa de rua inicial (café 5to2): `map = map2_s00`.

## 0. Estado visual verificado (13/12, 11h)

Prints só da janela, `map2_s00`, config final (mapa novo + itens + SSAO + bloom + volfog):
- Harry (modelo novo) está bom de longe; **a textura da jaqueta é de baixa resolução** (pixels visíveis de perto).
- Letreiro "CAFE 5to2", toldos vermelhos, copas das árvores, janelas: **ainda são as texturas originais de PS1 (64–128 px), só filtradas**. Bordas de recorte (toldo, folhas) saem em degraus.
- Média 30 fps (2 vblanks/quadro, é o ritmo nativo do jogo), pior quadro 50 ms.
- **Câmera colada nas costas do Harry (resolvido, QA 13/12 12h):** não é bug do modelo novo, nem das malhas novas, nem de botão de câmera do script. Causa: `control_style = ots` (câmera por cima do ombro) + `tps_camera_collision = 1`. O Harry nasce na porta do café; a câmera OTS não cabe atrás dele e a colisão a empurra até a nuca. Ela só volta ao normal quando o Harry anda. A receita antiga do script usava `1000` (Triângulo = abre o MAPA, "I don't have the map for this place."), então o Harry nunca andou e a câmera ficou colada. Testes em `map2_s00`, pad com Cima (`0010`) a partir de 32 s: `ots`: colada parado, normal andando; `ots` + `world_mesh = 0`: igual (não é das malhas novas); `classic`: câmera fixa normal; `ots` + `tps_camera_collision = 0`: câmera na distância certa, sem colar. Provas: `gamedata/qa/calib/cmp_v.jpg`. Possível melhoria de jogo (fora do escopo do QA): afrouxar a colisão da câmera OTS nos primeiros segundos/no spawn.

Conclusão: geometria e shading melhoraram um pouco, **textura continua sendo o maior gargalo visual** e é a prioridade.

## 1. Renderização e iluminação  (dono: agente LUZ)

- ✅ Névoa volumétrica (já existia, `PsyX_volfog_post.inc`)
- ✅ SSAO refeito sem faixas (agente PÓS, 13/12): AO por horizonte em fatias, sem normal reconstruída (a profundidade PGXP é afim por triângulo, e a normal desenhava a malha). Amostra fora da tela é descartada, o que acabou com a faixa de baixo. Fade pela distância de 8 a 18 m (some o terraço dos prims stock de profundidade constante). Profundidade linear em meia resolução, blur bilateral por profundidade e normal. A/B no mesmo quadro: listras \|dx\| 0,0152→0,0066 (map6_s03), 0,0113→0,0082 (map4_s03); 40 linhas de baixo 0,897→0,987. Prints em `qa/pos/ssao_ab_*.png` e relatório em `qa/pos/RELATORIO.md`
- ✅ Bloom (bright-pass + 2 níveis gaussianos, `bloom*` em `config.cfg`)
- 🟡 Sombras de contato (`PsyX_lighting.inc`, `contact_shadows*`): ray-march de 12 passos em meia resolução rumo à lanterna e ao céu, com upsample que respeita a profundidade. Funciona, mas o efeito é sutil: na rua mudou ~480 px no mesmo quadro (sob os toldos e no corpo do Harry), na escola 21 px. Custo de 0,7 a 1,9 ms de GPU, medido com a GPU disputada por outros jogos. **Fica desligado por padrão.** Prints em `qa/luz/lado_a_lado_contato_*.png` e `diff_contato_rua_x32.png`
- 🟡 Shadow map da lanterna: já existia (8192², ~1,7 ms) e as malhas novas do mundo entram nele (`GR_ShadowWorldMesh`, log `[SHADOWDIAG] … flActive=1`). Ainda falta print de uma sombra projetada por malha nova. Não há sombra para outras luzes: o jogo só tem a lanterna como luz dinâmica
- 🟡 GI aproximada (`ssgi*`): SSGI de 10 amostras em espiral (raio de 1,2 m) sobre o quadro atual, aplicada como bounce multiplicativo. Diferença máxima de 12/255 e média de 0,11/255 na rua, ou seja, invisível, e custa ~3,2 ms. **Fica desligado.** Print em `qa/luz/lado_a_lado_ssgi_rua.png`
- 🟡 Luz por pixel no mundo: a lanterna já é por pixel nas malhas novas, com `_n`/`_orm` (`GR_SetPbrTextures`). A luz ambiente do mapa (`Wm_Shade`) continua por vértice na CPU
- ✅ Estudo de ray tracing no macOS: `tools/RT_STUDY.md`. Benchmark Metal RT no M4: BVH de 14,5 ms, e 1 primário + 1 sombra + 1 AO = 1,75 ms. Decisão: **não implementar agora**, por exigir 2 a 4 semanas de ponte GL↔Metal e porque o RT atual é só Vulkan/Windows e não cobre as malhas novas
- 🟡 Modo BLEND nas malhas novas: o motor já pula as primitivas BLEND do glTF (`Wm_AddUnit` em `pc_world_mesh.c`). Falta o mapgen emitir as faces semitransparentes (`flags & 0x8000`) numa camada BLEND própria, porque hoje elas são fundidas em OPAQUE/MASK e a sombra sob os carros em `THRFE03` continua errada até regenerar os GLB (domínio do agente de mapas). Não validado no jogo
- ✅ Zonas escuras (agente PÓS, 13/12): o Cinematic (`post_process = 8`) zerava tudo abaixo de ~14/255. Agora tem pé e ombro suaves. Pixels em preto puro: 7,37%→0% (map3_s03), 4,64%→0% (map3_s04), 2,75%→0,01% (map6_s03), 2,26%→0,05% (map4_s03); média do recorte mais escuro 4,8→10,8 em map3_s04. Prints ×4/gama 0,45 em `qa/pos/dark_*_crops.png`, histogramas em `dark_*_hist.png`
- 🟡 Cadeia HDR opcional (agente PÓS): `post_hdr` (mundo em RGBA16F para AO/névoa/bloom, bloom em luz linear com joelho suave), `post_dither` (TPDF de 1 LSB) e `tonemap = 4` (ombro só no mundo, antes do HUD). Funciona, o visual fica igual (−0,4/255 de média) e o HUD não é tocado. **Sem ganho mensurável de níveis**, porque o mundo ainda é desenhado em 8 bits, e o passe extra custa ~1 ms. **Fica desligado por padrão**

## 2. Anti-aliasing  (dono: agente AA)

Prints em `build/gamedata/qa/aa/` (cutscene do café sem input = mesmo quadro nos dois binários: `cut_antes_t55.png` × `cut_depois_t55.png`; rua: `antes_t60.png` × `depois3_t60.png`; crops `zoom_*_antes_depois.png`, `cmp_tree.png`). Custos medidos com outros 2–3 jogos de outros agentes rodando no mesmo M4: valores absolutos inflados, diferenças pequenas ficam dentro do ruído.

- 🟡 MSAA 4x (limite do Apple GL; o clamp a `GL_MAX_SAMPLES` está no PsyCross)
- ✅ **Causa raiz achada:** o VAO das malhas novas (mundo GLB, itens, personagens) não habilita `a_geom3d`, então o shader as tratava como prim 2D e amostrava a textura em *nearest* no mip 0, ignorando `texture_filter`. Daí os degraus de texel nas bordas MASK de perto e o brilho/moiré à distância. Corrigido em `GR_DrawModernMesh` (`glVertexAttrib1f(a_geom3d, 1)`). Agora mips + anisotrópico (`texture_filter` 3–6) valem para elas. Print: `zoom_harry_antes_depois.png` (moiré da camisa e cintilação da jaqueta somem).
- ✅ Alpha-to-coverage nos materiais MASK das malhas novas (`alpha_to_coverage = 1`, padrão). Com MSAA: `GL_SAMPLE_ALPHA_TO_COVERAGE` + `ALPHA_TO_ONE`, alpha afiado `(a-0.5)/fwidth(a)+0.5`; sem MSAA, só o corte com cobertura preservada. Só no alvo interno multisample (fora do RT/receiver e de FBOs de VRAM). Print: `zoom_tornfringe_antes_depois.png`, `zoom_fringe_antes_depois.png`.
- ✅ Contorno das texturas CLUT originais (copas, sprites 3D): o corte por "qualquer tap opaco" virava blocos de texel; agora, em prim 3D opaco filtrado, a forma vem de Catmull-Rom 4×4 da máscara com limiar 0,5 (só em fragmentos de borda). Aditivos/subtrativos ficam como antes. Print: `cmp_tree.png` (losangos → silhuetas suaves). Efeito colateral: a copa fica um pouco menos densa, mais fiel ao PSX (o corte antigo dilatava meio texel).
- ✅ Pós-AA (busca de borda em luma estilo FXAA de alta qualidade, implementação própria) como último passe do mundo, depois de bloom e antes do OT2 (HUD/legenda/fade), em `PsyX_aa.inc` (`post_aa = 0/1/2`, padrão 0). HUD não é tocado: `zoom_hud_antes_depois.png` é idêntico. SMAA completo não foi feito: precisaria das LUTs de área/busca. Custo: **0,42–0,50 ms** (1) e **0,33–0,46 ms** (2) por quadro a 1920×1080, medido pela própria query do passe. Desde 13/12 isso sai no campo `aa=` da linha `[POST]` do log, junto com os outros passes do pós; o `[AA]` saiu. O pós-AA agora roda depois do passe Grade (tone map/dither do mundo), ainda antes do OT2.
- 🟡 Custo do A2C + contorno CLUT: o balde "PSX prims" (inclui malhas de mundo) foi de 4,1–5,5 ms (off) para 6,1–7,6 ms (on), mas o GPU do quadro inteiro oscilou entre 18 e 50 ms nas mesmas rodadas, por causa dos jogos dos outros agentes. Refazer o A/B com a máquina livre; estimativa: ≤ 2 ms.
- ⬜ TAA: **não implementado, de propósito.** O mundo sai da OT do PSX sem buffer de velocidade, com neve/partículas, névoa volumétrica, dither PSX e o gerador de quadros já reprojetando. O jitter teria de entrar na projeção PGXP e no caminho afim. O risco de ghosting é alto e não há ganho que MSAA 4x + A2C + pós-AA já não deem. Reavaliar só com um buffer de velocidade.
- ✅ Mipmaps com preservação de cobertura de alpha (malhas novas): o alpha sobe 25% por nível de mip no shader (sem custo de upload). Anisotrópico já existia (`texture_filter` 6 = 16x) e agora chega às malhas novas. 🟡 Overrides hi-res 32-bit legados (`hires_override`) continuam com corte 0,5 simples.
- Perfis: **Alto** = `msaa 4`, `texture_filter 6`, `alpha_to_coverage 1`, `post_aa 1`. **Ultra** = o mesmo com `post_aa 2`. Padrões do `config.cfg` versionado: `alpha_to_coverage 1`, `post_aa 0`.
- ❗ O que sobra de "degrau" no toldo rasgado, nas letras do letreiro e no cabelo é **arte da textura** (máscara pixelada na própria imagem 1024²), não amostragem. Fica com TEXTURAS (seção 3, "Reconstrução das bordas de alpha").

## 3. Texturas  (dono: agente TEXTURAS)

Infra pronta: `hires_override.c`, "pieces" por retângulo, PBR `_n`/`_orm`, instaladores em `tools/texgen/`.

- 🟡 Exteriores: 13 conjuntos 2048² PBR + 14 regiões instaladas (42 PNG). ✅ `THR0002F.p01` (madeira virou grade de ferro) foi removido: atlas em `hqtex/exterior/_rejected_THR0002F.p01`, peças em `load/.texturas_backup/BG/THR0002F/`; a página agora usa o upscale
- ✅ **Lote 2 Codex (13/12 14:16–14:33, 9 imagens), integrado.** As células da IA foram compostas sobre o upscale 2048 (`pick_regions` corr ≥ 0,6 + `interior_compose`), com PBR derivado. 14 páginas instaladas em `hqtex/exterior/`; 147 GLBs reconstruídos (um chunk por processo, ver nota do mapgen abaixo; backup em `load/.texturas_backup/BG_ia2/`; desfazer com `hqtex/texturas-ia/instalar_ia.py --desinstalar`):
  - THR2001F.p00, THR8101F.p00, THR5901F.p00, THRB401F.p00;
  - THR0002F.p00/p02/p03, THR0003F.p09/p13, THR0004F.p02/p06;
  - RSULH3.p01, SPRG2F.p01/p02.

  Prints antes/depois no mesmo ponto (TP + câmera em 1ª pessoa): `qa/texturas-ia/lote2/rua_*.png`, `spr_*.png`, `rsu_1_*.png` e `instalado_*.png`.
  Proveniência (exec, prompt, entrada, saída, regiões): `hqtex/texturas-ia/LOTE2.md` e as entradas em `hqtex/exterior/index.json`.
  Ficaram de fora: THR5801F.p12 (muda pouco e não aparece em nenhum print), ER_CHRC1.p03/p04 (os prints da igreja caem no diálogo; atlas pronto, falta validar) e PTCAR.p00 (nenhum chunk usa).
- ✅ Vidro do ônibus (`ER_BUS4F.p01`, o único que o jogo desenha): peça `vidro4f`, com o vidro da IA (`trincas`) dentro das janelas e o upscale da própria 4F no resto. Ela substitui a peça que o Codex tinha instalado, gerada sobre `ER_BUS2F.p01` (painel e caixilhos de outra página). Prints: `qa/texturas-ia/lote2/onibus_vidro_*.png` e `onibus_codex_vs_vidro4f_*.png`
- 🟡 **Bug do mapgen (dono do `tools/mapgen`)**: o cache de layer (memória e `build/mapgen_tex_cache`) usa `TIM__MODO__rNN…` + assinatura da hq, sem a máscara de UV do chunk. O primeiro chunk que monta a layer define onde a página hq é pintada, e os outros herdam isso. Uma reconstrução em lote pode perder páginas novas em parte dos chunks. Contorno: um Blender por chunk com `--tex-cache` próprio (`instalar_ia.py construir()`)
- ⬜ **Próxima geração Codex (após 19:14)**, lista exata em `pending_after_codex_reset_19_14` no `hqtex/exterior/index.json`:
  - THR5801F.p12: página inteira;
  - THRB401F.p00: cerca e placa BACHMAN, fora das 5 regiões aceitas;
  - ER_BUS4F.p01: vidro gerado direto desta página, com trincas finas (a tentativa `vidro` virou bolhas);
  - ER_BUS1F.p00/p01, ER_BUS2F.p00, ER_BUS3F.p01–p05, ER_BUS4F.p00: uma imagem por página, porque a folha 4×4 não deu ganho em bancos e teto;
  - DRG04.p00 e DRG01.p02: rejeitadas na composição;
  - validar em jogo os outros DR*/DRU* da folha do ônibus;
  - ER_CHRC1.p03/p04: só validar, não precisa gerar.

  A imagem de monstro do Codex (`hqtex/_codex_monstros/exec-aaefaa42….png`) fica para o agente MONSTROS e não foi integrada.
- 🟡 Interiores: 47 texturas / 26 TIMs instaladas (~9% da área dos polígonos de interior)
- ✅ **Upscale local por rede** (`tools/texgen/upscale.py`; 4x-UltraSharp foi escolhido depois de comparar com RealESRGAN x4plus/anime6B/general-v3 e SwinIR-M; de-dither + rede só nas regiões UV + alpha reconstruído; cache por hash). Os 128 `THR*.glb` foram reconstruídos e instalados (backup em `load/.texturas_backup/BG/`). Print: `qa/texturas/zoom_letreiro_antes_depois.png`
- ✅ Upscale dos interiores: 3522 páginas, 345 GLBs não-THR reconstruídos e instalados (backup em `load/.texturas_backup/BG/`). Prints: `qa/texturas/interior_HP0202_textura_antes_depois.png` e `interior_hospital_antes_depois.png` (`map3_s00`)
- ✅ Letreiro "CAFE 5to2" recriado em fonte vetorial (`tools/texgen/sign_cafe.py`: CAFE em SuperClarendon Black Italic com tubo de neon liso, 5to2 em Bodoni 72 Bold; peça exata `hqtex/signs/THR1201F/128_128_191_255.p08–p10`; `THR0001.glb` reconstruído e instalado, o anterior está em `load/.texturas_backup/BG_r1/`). Print: `qa/texturas/r2_letreiro_antes_depois.png` (o 3º quadro usa o binário com o fix `a_geom3d`; com o binário de 09:34 as bordas ficam em degraus). O "t" de "to" quase some no jogo (fino e escuro sobre fundo escuro)
- ✅ Copas das árvores: são billboards stock (`Gfx_BillboardDraw`), e o sprite vem de `TIM/BG_ETC.TIM` (4bpp 128×256, 11 linhas de CLUT, carregado no boot). Instalado `load/TIM/BG_ETC.TIM.p00–p10.png` (`upscale.py --tim-rows`), e o log mostra `[LOOSE/HIRES] … BG_ETC.TIM: 11 loose CLUT-row override(s)`. Funciona com o binário atual de `pc_port/build`. Print: `qa/texturas/r2_copa_antes_depois.png`
- 🟡 Toldos vermelhos e franja (vistos de baixo e de frente): a textura no GLB já tem alpha liso. Os degraus vêm do motor: a malha moderna não tem o atributo `a_geom3d`, então `v_geom3d = 0` e o shader faz amostragem nearest em todo o GLB do mundo. O fix (`glVertexAttrib1f(a_geom3d, 1.0f)` em `GR_DrawModernMesh`, `PsyCross/src/render/PsyX_render.cpp`) está no working tree **sem commit**, e o binário de `pc_port/build` (13/12 09:34) é anterior a ele. Com o binário recompilado (`build-tex`) os toldos ficam lisos: `qa/texturas/r2_toldo_antes_depois.png`, 3º quadro. ⬜ **Recompilar `pc_port/build`.** Os rasgos escuros da franja são desenho original, não serrilhado
- ✅ Jaqueta/rosto do Harry: `HERO.glb` com imagens de 1024/2048 via `glb_retex.py upscale`, UV intacto (print `qa/texturas/zoom_jaqueta_antes_depois.png`; original em `load/.texturas_backup/CHARA/`). 🟡 Cybil já tem base 2048, sem mudança. Lisa (base 1024) não mudou: o ganho é pequeno para +VRAM
- 🟡 Segundo lote Codex: foi o lote 2 acima. A folha `ER_BUS*` + DR*/DRU* (exec fa681d2e) está composta em `hqtex/texturas-ia/pecas1/` mas **não instalada**: não houve ganho visível em bancos e teto (prints `qa/texturas-ia/bus/`). As texturas de interior de `tools/texgen/interior_prompts.md` não foram geradas e continuam pendentes
- ✅ Medidor de cobertura: `tools/texgen/coverage.py` → `tools/texgen/coverage.json`. Hoje: 98,9% da área de polígonos do jogo com textura nova (THR 100%: IA 61,7% + upscale 38,2%; interiores 70–100%, quase tudo upscale)
- ⬜ BC7/DDS: não feito. O driver do Mac decodifica BC7 na CPU (`[DDS] BC7 … NOT supported`). A VRAM do mundo não mudou (1024² por página, como antes); o HERO custa +64 MB

## 4. Mapas (43 diretórios em `src/maps`, não 45)  (dono: agente QA/COBERTURA; texturas/geometria atualizam a coluna deles)

Geometria: 473/473 IPD convertidos para `gamedata/load/BG/*.glb` (a partir da geometria original, **não remodelada**). Colunas: GEO = GLB carrega; TEX = cobertura de textura nova; ITENS = itens do mapa trocados; MONSTROS; VAL = validado in-game com print.

| Mapa | Área (config → vista no print) | Carga | fps / pior quadro | TEX | ITENS | MONSTROS | VAL | Problemas visuais | Print 1 |
|---|---|---|---|---|---|---|---|---|---|
| map0_s00 | Old Silent Hill - intro → **Interior do ônibus abandonado (intro)** | ✅ | 33.6 ⚠3 / 51 ms | 0% | ⬜ | ⬜ | 🟡 | Cena muito escura; recortes de folhagem nas janelas em degraus; assentos/teto em baixa resolução. | `map0_s00/shot1_t20.png` |
| map0_s01 | Old Silent Hill - café → **Café 5to2: cena com Cybil (FMV + cena com legendas)** | ✅ | 15.5 ⚠3 / 717 ms | 100%¹ | ⬜ | ⬜ | 🟡 | Pixelização no cabelo/nuca da Cybil; a cena não termina com o Start, ficou nela os 75 s; FMV de ~17 s no carregamento. | `map0_s01/shot1_t20.png` |
| map0_s02 | Old Silent Hill - áreas bônus → **Ônibus da intro (mesma cena do map0_s00)** | ✅ | 24.3 ⚠3 / 304 ms | 0% | ⬜ | ⬜ | 🟡 | Igual ao map0_s00; não é uma área nova. | `map0_s02/shot1_t20.png` |
| map1_s00 | Escola - 1F, pátio, porão → **Corredor da escola 1F** | ✅ | 23.5 ⚠2 / 190 ms | 0% | ⬜ | ⬜ | 🟡 | Quase tudo preto fora da lanterna; Harry fica parado contra a parede; 1º print com câmera colada nas costas (OTS). | `map1_s00/shot1_t20.png` |
| map1_s01 | Escola - 2F → **Sala de aula 2F + tela de exame da 'mão da estátua'** | ✅ | 24.9 ⚠3 / 117 ms | 0% | ⬜ | ⬜ | 🟡 | O tour parou na tela de exame de objeto (X de pular legenda acionou); janelas e carteiras ok; 3 de 4 prints iguais. | `map1_s01/shot1_t20.png` |
| map1_s02 | Escola Otherworld - 1F e pátio → **Pátio da escola Otherworld (círculo no chão, arbustos)** | ✅ | 20.8 ⚠3 / 133 ms | 8.2% | ⬜ | ⬜ | 🟡 | Arbustos com recorte serrilhado/ruidoso; escuro; só o círculo do chão lê bem. | `map1_s02/shot1_t20.png` |
| map1_s03 | Escola Otherworld - 2F e telhado → **Otherworld 2F: corredor com grades e estruturas metálicas** | ✅ | 22.3 ⚠2 / 151 ms | 0% | ⬜ | ⬜ | 🟡 | Ferrugem em baixa resolução; grandes planos pretos sem luz; sem erro de geometria visível. | `map1_s03/shot1_t20.png` |
| map1_s04 | (não usado) → **Mapa 'não usado': vazio escuro, Harry minúsculo com halo** | ✅ | 28.4 ⚠3 / 84 ms | 0% | ⬜ | ⬜ | 🟡 | Sem geometria desenhada (esperado para mapa não usado); câmera muito longe. | `map1_s04/shot1_t20.png` |
| map1_s05 | Escola - chefe (Split Head) → **Otherworld: sala do chefe, silhueta amarela saturada** | ✅ | 28.8 ⚠3 / 115 ms | 16.9% | ⬜ | ⬜ | 🟡 | Figura amarela estourada (efeito/textura do chefe) e cone escuro no último print; cenário quase preto. | `map1_s05/shot1_t20.png` |
| map1_s06 | Escola - 1F e porão pós-chefe → **Cena com mulher de azul + corredor com gradil** | ✅ | 17.7 ⚠3 / 117 ms | 0% | ⬜ | ⬜ | 🟡 | FMV de 16 s; listras horizontais de ruído no topo do quadro no 2º print; corredor ok. | `map1_s06/shot1_t20.png` |
| map2_s00 | Old Silent Hill - ruas → **Rua do café 5to2 (Old Silent Hill)** | ✅ | 23.3 ⚠3 / 257 ms | 🟡 100%¹ (nota TEXTURAS: letreiro com contorno limpo; franja, toldo por baixo e copas ainda pixelados; confirmado no pós-textura) | ⬜ | ⬜ | 🟡 | Print antigo (GLB regenerado depois, ver tabela pós-textura): jaqueta do Harry pixelada de perto, toldos/letreiro/copas em degraus; 1º print câmera colada (OTS + colisão na porta do café). | `map2_s00/shot1_t20.png` |
| map2_s01 | Igreja → **Igreja: Dahlia de capuz e Harry** | ✅ | 17.7 ⚠3 / 67 ms | 0% | ⬜ | ⬜ | 🟡 | FMV de 14 s; interior bom (bancos, crucifixo); capuz da Dahlia pixelado; parede de fundo borrada. | `map2_s01/shot1_t20.png` |
| map2_s02 | Central Silent Hill - ruas → **Ruas de Central SH (Hot Dog, Tramp Bar, Flowers)** | ✅ | 31.7 ⚠2 / 62 ms | 0% | ⬜ | ⬜ | 🟡 | Letreiros e persianas borrados (4× Lanczos sobre 64–128 px); faixa horizontal escura ~30 px na parte baixa do quadro; calça do Harry com padrão pontilhado. | `map2_s02/shot1_t20.png` |
| map2_s03 | (não usado) → **Mapa 'não usado': rua vazia em névoa, texto NO STAGE!** | ✅ | 17.9 ⚠2 / 134 ms | 100%¹ | ⬜ | ⬜ | 🟡 | Esperado (mapa não usado); só névoa e asfalto. | `map2_s03/shot1_t20.png` |
| map2_s04 | Delegacia (Central SH) → **Interior de paredes vermelhas com balcão (config diz Delegacia)** | ✅ | 31.8 ⚠2 / 55 ms | 0% | ⬜ | ⬜ | 🟡 | Fio branco estourado atravessando a parede no 2º print (sliver/z-fighting); paredes vermelhas lisas, sem detalhe. | `map2_s04/shot1_t20.png` |
| map3_s00 | Hospital - até Kaufmann → **Corredor do hospital (Alchemilla) com porta** | ✅ | 40.5 ⚠2 / 38 ms | 0% | ⬜ | ⬜ | 🟡 | 1º print câmera colada; Harry encosta na porta e para; bordas das portas recortadas. | `map3_s00/shot1_t20.png` |
| map3_s01 | Hospital - 1F e porão pós-Kaufmann → **Corredor verde com cartazes** | ✅ | 36.0 ⚠2 / 48 ms | 5.6% | ⬜ | ⬜ | 🟡 | Cartazes borrados; Harry empaca na porta; resto ok. | `map3_s01/shot1_t20.png` |
| map3_s02 | Hospital - cena da loja de antiguidades → **Porta de ferro enferrujada** | ✅ | 51.3 / 31 ms | 0% | ⬜ | ⬜ | 🟡 | 1º print câmera colada; no 3º a parede corta o Harry (câmera OTS dentro da geometria). | `map3_s02/shot1_t20.png` |
| map3_s03 | Hospital Otherworld - 3F e 2F → **Otherworld 3F: corredor + enfermeira; GAME OVER** | ✅ | 46.3 / 50 ms | 3.8% | ⬜ | ⬜ | 🟡 | Harry morto pela enfermeira em ~50 s; ferrugem bonita, grandes planos pretos. | `map3_s03/shot1_t20.png` |
| map3_s04 | Hospital Otherworld - 1F → **Otherworld 1F: quarto com leitos, porta laranja** | ✅ | 46.7 / 32 ms | 0% | ⬜ | ⬜ | 🟡 | Azulejo ferrugem legível sob a lanterna; resto preto; sem erro. | `map3_s04/shot1_t20.png` |
| map3_s05 | Hospital Otherworld - porão → **Otherworld porão: corredor; GAME OVER** | ✅ | 54.3 / 17 ms | 30.3% | ⬜ | ⬜ | 🟡 | Harry morto por monstro logo no início; só o 1º print mostra cena. | `map3_s05/shot1_t20.png` |
| map3_s06 | Hospital - 1F pós-Otherworld → **Quarto/corredor 1F pós-Otherworld** | ✅ | 52.1 / 30 ms | 0% | ⬜ | ⬜ | 🟡 | Igual ao map3_s00 em estilo; bordas recortadas na porta; sem erro. | `map3_s06/shot1_t20.png` |
| map4_s00 | (não usado) → **Mapa 'não usado': rua em névoa (legenda 'Cheryl. Where could you be?')** | ✅ | 31.4 / 34 ms | 0% | ⬜ | ⬜ | 🟡 | Usa os 26 trechos de rua (4,1 GB de footprint no pico) mesmo sendo mapa não usado. | `map4_s00/shot1_t20.png` |
| map4_s01 | Green Lion Antiques (normal + Otherworld) → **Green Lion Antiques (loja escura)** | ✅ | 47.4 / 30 ms | 10.5% | ⬜ | ⬜ | 🟡 | 1º print câmera colada com ruído/listras no casaco; cenário quase preto. | `map4_s01/shot1_t20.png` |
| map4_s02 | Central SH Otherworld - ruas → **Rua Otherworld com portão 'ALCHEMILLA HOSPITAL'** | ✅ | 49.5 / 29 ms | 0% | ⬜ | ⬜ | 🟡 | Placa legível; piso metálico ferrugem; muito escuro. | `map4_s02/shot1_t20.png` |
| map4_s03 | Shopping e chefe → **Otherworld: estrutura metálica + elevador amarelo** | ✅ | 45.9 / 28 ms | 0% | ⬜ | ⬜ | 🟡 | Faixas verticais pretas (geometria sem luz/textura) no 1º print; muito escuro. | `map4_s03/shot1_t20.png` |
| map4_s04 | Hospital - 1F (cena da Lisa) → **Quarto de hospital Otherworld, porta laranja** | ✅ | 45.5 / 31 ms | 0% | ⬜ | ⬜ | 🟡 | Bom efeito de lanterna; resto preto. | `map4_s04/shot1_t20.png` |
| map4_s05 | Central SH Otherworld - chefe Floatstinger → **Rua Otherworld com portão Alchemilla (chefe Floatstinger)** | ✅ | 53.8 / 28 ms | 0% | ⬜ | ⬜ | 🟡 | 1º print câmera colada com listras horizontais no casaco; resto escuro. | `map4_s05/shot1_t20.png` |
| map4_s06 | (não usado) → **Mapa 'não usado': rua em névoa** | ✅ | 43.3 / 37 ms | 0% | ⬜ | ⬜ | 🟡 | Usa 27 trechos de rua (4,1 GB no pico); sem erro visível. | `map4_s06/shot1_t20.png` |
| map5_s00 | Esgoto - níveis baixo e alto → **Esgoto: corredor com canos** | ✅ | 28.3 / 434 ms | 8.6% | ⬜ | ⬜ | 🟡 | Câmera colada no 1º print (listras no casaco); borda direita com blocos recortados; quase tudo preto. | `map5_s00/shot1_t20.png` |
| map5_s01 | Resort Area → **Resort Area à noite: cerca de arame, jardim** | ✅ | 29.2 / 193 ms | 5.5% | ⬜ | ⬜ | 🟡 | Muito escuro, Harry é quase silhueta preta; 4º print preto/uniforme. | `map5_s01/shot1_t20.png` |
| map5_s02 | Annie's Bar e Indian Runner → **Interior escuro (Annie's Bar / Indian Runner)** | ✅ | 27.5 / 97 ms | 0% | ⬜ | ⬜ | 🟡 | Câmera colada no 1º print com ruído no casaco; ambiente quase preto. | `map5_s02/shot1_t20.png` |
| map5_s03 | Norman's Motel → **Quarto/garagem de motel: TV vermelha, porta de enrolar** | ✅ | 32.5 / 66 ms | 0% | ⬜ | ⬜ | 🟡 | Câmera colada nos prints 3–4 (porta de enrolar); fora da lanterna, preto. | `map5_s03/shot1_t20.png` |
| map6_s00 | Resort Area Otherworld → **Resort Otherworld: piso metálico perfurado na chuva** | ✅ | 36.1 / 54 ms | 0% | ⬜ | ⬜ | 🟡 | Prints quase pretos; só piso e Harry lidos; log: [IPD-RELOC] 'geometria possivelmente faltando' (4×). | `map6_s00/shot1_t20.png` |
| map6_s01 | Barco no píer → **Cabine do barco (boia salva-vidas, janelas venezianas)** | ✅ | 35.1 / 61 ms | 0% | ⬜ | ⬜ | 🟡 | Escuro; boia e janela com bom contraste; sem erro. | `map6_s01/shot1_t20.png` |
| map6_s02 | Píer e farol → **Píer/farol: deque** | ✅ | 31.1 / 58 ms | 0% | ⬜ | ⬜ | 🟡 | Piso laranja/branco estourado e borrado (textura ampliada com mancha clara); faixa escura horizontal na parte baixa; log: [IPD-RELOC] 'geometria possivelmente faltando' (4×). | `map6_s02/shot1_t20.png` |
| map6_s03 | Esgoto até o parque → **Esgoto até o parque** | ✅ | 36.1 / 61 ms | 5.3% | ⬜ | ⬜ | 🟡 | Câmera colada no 1º print; faixas verticais pretas (planos sem textura/luz). | `map6_s03/shot1_t20.png` |
| map6_s04 | Parque - chefe Cybil, rapto da Alessa → **Parque de diversões à noite** | ✅ | 38.3 / 79 ms | 0% | ⬜ | ⬜ | 🟡 | Faixa vertical preta larga no 2º print; muito escuro; 1º print legível. | `map6_s04/shot1_t20.png` |
| map6_s05 | (não usado) → **Mapa 'não usado': poste e plataforma escuros** | ✅ | 39.8 / 67 ms | 0% | ⬜ | ⬜ | 🟡 | Quase preto; poste e lixeira lidos. | `map6_s05/shot1_t20.png` |
| map7_s00 | Nowhere - hospital 1F, cena da Lisa → **Hospital 1F: cena da Lisa ('Harry… help me…')** | ✅ | 26.4 / 67 ms | 0% | ⬜ | ⬜ | 🟡 | FMV de 13 s; 1º print preto (fade); cena em tempo real legível; listras horizontais no 2º/3º print; log: [IPD-RELOC] 'geometria possivelmente faltando' (2×). | `map7_s00/shot1_t20.png` |
| map7_s01 | Nowhere → **Nowhere: sala ensanguentada, corredor** | ✅ | 38.0 / 69 ms | 0% | ⬜ | ⬜ | 🟡 | Paredes de carne/ferrugem boas sob a lanterna; resto preto. | `map7_s01/shot1_t20.png` |
| map7_s02 | Nowhere - Alessa × Dahlia → **Nowhere: quarto com cama e parede orgânica** | ✅ | 37.6 / 66 ms | 0% | ⬜ | ⬜ | 🟡 | Boa leitura da parede; sem erro. | `map7_s02/shot1_t20.png` |
| map7_s03 | Nowhere - chefe final → **Arena do chefe final; GAME OVER** | ✅ | 42.6 / 50 ms | 0% | ⬜ | ⬜ | 🟡 | Harry morto no 2º print; arena e hastes legíveis; sem erro. | `map7_s03/shot1_t20.png` |

Rodada baseline de 13/12 (11h42–12h37, `build/SilentHillPC`, 75 s por mapa, `control_style = ots`, config do usuário): `pc_port/build/gamedata/qa/tour/20261213_baseline/` (`report.md`, `results.json`, `<mapa>/shotN_tS.png` + log, `sheets/sheet_map0..7.jpg` = contact sheet por grupo). Prints novos de 3 mapas depois que o agente TEXTURAS regenerou os GLB `THR*` às 12h21: `tour/20261213_pos-tex/` (inclui `antes_depois_map2_s00.jpg`). Repetir: `python3 tools/qa/tour.py run [--binary build-luz/SilentHillPC --label luz]` (README em `tools/qa/`).

Leitura da tabela:
- **Carga ✅** = o mapa subiu, renderizou e o processo ficou vivo até o fim; nenhum dos 43 caiu, nenhum teve `reject`; "(FMV)" = tocou uma FMV de 13–17 s (isso é o "pior quadro" gigante do log, não é falha de desempenho).
- **fps / pior quadro**: fps médio ponderado por quadros do log / pior quadro fora da primeira janela (carga). ⚠N = havia N jogos de outros agentes rodando ao mesmo tempo (M4 compartilhado), então o fps desses mapas é pessimista; mapas sem ⚠ (maioria dos map3–map7) foram medidos com a máquina quase livre.
- **TEX** = % da área dos chunks GLB decodificados naquele mapa que usa textura nova (`coverage.json` do agente TEXTURAS, ponderado pelos chunks vistos no log; chunk desenhado em stock não entra na conta). ¹ = o GLB foi regenerado depois do print: o print mostra a textura antiga. Fora THR, só `map1_s02/s05`, `map3_s01/s03/s05`, `map4_s01`, `map5_s00/s01`, `map6_s03` têm algo (3,8–30%); o resto está em 0%.
- **VAL 🟡** em todos: carregam e renderizam, mas nenhum está bom o bastante para ✅ (escuros demais, texturas em baixa, artefatos abaixo).
- ITENS e MONSTROS seguem ⬜ (nada trocado no mapa ainda; o tour só caminha, não pega item).

Padrões que se repetem (donos entre parênteses):
1. **Câmera colada no 1º print** (map1_s00, map2_s00, map3_s00/s02, map4_s01/s05, map5_s00/s02/s03, map6_s03): é o `control_style = ots` + `tps_camera_collision = 1` no ponto de spawn (porta/corredor estreito); some assim que o Harry anda. Ver seção 0. (câmera/LUZ)
2. **Interiores e Otherworld quase pretos fora da lanterna**, com grandes planos pretos e Harry virando silhueta (map1, map4_s01–s05, map5, map6, map7): causa não investigada: os `[WORLDMESH] active` dos interiores mostram `light=1/2`, e interior de SH1 é escuro por natureza, mas aqui planos inteiros caem em preto absoluto. Comparar com `world_mesh = 0` antes de culpar as malhas. (LUZ)
3. **Listras horizontais de ruído** no casaco/gola do Harry de perto (map1_s00, map4_s01/s05, map5_s00/s02) e no topo do quadro em cenas (map1_s06, map7_s00); **faixa escura horizontal de ~30 px** na parte baixa do quadro nas ruas (map2_s02, map2_s00, map6_s02; também com `world_mesh = 0`, então não vem das malhas novas). (LUZ/motor)
4. **Faixas verticais pretas / planos sem textura**: map4_s03, map6_s03, map6_s04; `[IPD-RELOC] … expect missing geometry` no log de map6_s00, map6_s02, map7_s00. (MAPA/motor)
5. **Copas e folhagem em degraus (MASK sem suavização)** em map0_s00, map1_s02 e na rua. (AA/TEXTURAS)
6. **Mapas "não usados"** (map1_s04, map2_s03 "NO STAGE!", map4_s00, map4_s06, map6_s05) carregam sem erro; map4_s00/s06 reaproveitam os trechos da rua e custam 4–5 GB.
7. Warnings que aparecem em **todos** os 43 logs: `UNSUPPORTED … GLD_TEXTURE_INDEX_2D_ARRAY is unloadable and bound to sampler type (Float) - using zero texture` (um sampler aponta para textura que não carrega) e `[HIRES] invalidated stale entry vram=(768,0 …)` em 32. (motor)
8. O tour pode terminar em GAME OVER: map3_s03, map3_s05, map7_s03 (monstro mata o Harry parado/andando em linha reta). Em map1_s01 ficou preso na tela de exame "mão da estátua".

## 5. Itens  (dono: itens já entregues; QA valida)

Prints: `build/gamedata/qa/itens2/` (sandbox `build/qa-itens2`, `control_style = ots`, roteiros em `qa/itens2/tools/steps_*.txt`, driver `tools/itemgen/held_shots.py`). Encaixe medido por `tools/itemgen/held_fit.py` (folhas `held_fit/encaixe_plm_x_glb.png`, `world_fit/encaixe_chao.png`).

- ✅ 75 GLBs em `gamedata/load/ITEM/` (suprimentos, chaves, equipamento, relíquias, munição) — `tools/itemgen/ITEMS.md`
- ✅ Troca no mundo (`pc_world_item.c`) sem mexer em coleta/brilho/posição
- ✅ Armas em mão, as 11, com GLB orientado pelo PLM original (tabela `s_ItemPose`: rotação + escala + translação no frame do osso 10). Antes o encaixe só por caixa deitava as armas longas. Pistola, espingarda, rifle e hyper blaster na mira OTS: `folha_armas_mira_ots.png`; faca, cano, martelo, machado, motosserra, katana e furadeira na mão direita: `folha_armas_corpo_a_corpo_mao.png`; repouso das armas de fogo (ficam atrás da perna): `folha_armas_fogo_mao.png`. Log: `active ITEM/UNQ80..86, UNQA0..A3` em `held_final2/game.log`.
- ✅ Itens no chão com pose medida (cano, faca, martelo, motosserra, furadeira, katana, espingarda ×2, rifle, kit, bebida, ampola, munições, galão). Cano no beco antes da coleta e motosserra na vitrine da loja (`map2_s00`): `folha_chao_cano_motosserra.png`. Machado no chão (`MOV1_HID`, nome genérico usado 2× em `map4_s01`) fica no encaixe por caixa de propósito.
- ✅ Coleta de ponta a ponta (`map2_s00`, cano do beco): aviso "There is a Steel pipe", X duas vezes, `[INV] +129`, o cano some do chão e o inventário o lista (`mundo/04_cano_prompt.png` a `13_inv6.png`, `mundo/game.log`).
- ✅ `UNQ40` = chave do saguão no modelo moderno (`pc_item_unq.c`); a leitura de disco continua no `switch` do jogo. Inventário mostra a chave dourada: `inventario/18_inv17.png`, `mundo/10_inv3.png`.
- ✅ Inventário 3D com os mesmos GLBs: volta completa com todas as armas, munições, lanterna, rádio, galão e chave (`inventario/*.png`). O item equipado sai do carrossel e aparece no quadro "Equipment"; com a faca equipada a pistola volta ao carrossel (`inventario_faca/`). Comportamento do jogo, não falha.
- 🟡 Cores dos GLBs de arma (laranja/azul-petróleo da textura gerada) destoam do cenário com neblina. Pose e escala estão certas; é acabamento de textura do itemgen. Pendente: plano em HANDOFF "ARMAS" (interrompido sem mudanças).
- 🟡 O primeiro equipar logo após um TP/carga pesada pode mostrar o PLM original por alguns segundos: o worker de GLB é FIFO e decodifica os blocos do mapa antes do item (visto na espingarda: ~11 s). Depois fica residente enquanto estiver na mão. Pendente: plano em HANDOFF "ARMAS".
- ⬜ Brilho (glint) do item no chão: não isolado em print (cenas escuras de `chao/`).
- ⬜ Exame de item (comando "Look") não exercitado.

## 6. Personagens  (dono: agente MONSTROS cobre também NPCs)

- ✅ Harry (HERO) + variantes Play-As; ✅ Cybil (SIBYL); ✅ Lisa
- ✅ Textura da jaqueta do Harry em alta (ver seção 3; `qa/texturas/zoom_jaqueta_antes_depois.png`)
- 🟡 Dahlia (DARIA), Alessa (AR), Cheryl (SRL), Kaufmann (KAU; "Michael" é o primeiro nome dele, não é outro personagem) e MonsterCybil (MSB): o caminho humanoide já carrega `gamedata/builtin/CHARA/*.glb` (malha de ~550 vértices, não é alta resolução). Não fiz remake em alta: recriar o design desses personagens fica de fora (ver nota da seção 7). Um modelo próprio do usuário entra como `load/CHARA/<NOME>.glb` pelo caminho humanoide que já existe.
- ⬜ Demais NPCs/chefes sem regra humanoide (Cat, Flauros, LittleIncubus, Ghost Doctor, Incubus...): só pelo caminho SH_RIG da seção 7
- Rodada MONSTROS 2b (13/12): NPCs humanos (Dahlia, Alessa, Cheryl, Kaufmann) **não** foram remodelados. Eles têm aparência própria da Konami, e um "modelo moderno" deles seria recriação do design, que fica de fora (mesma nota da seção 7). Continuam no caminho humanoide da linha acima.

## 7. Monstros  (dono: agente MONSTROS)

Fonte de verdade da lista: `src/maps/chara_global/` e `src/maps/characters/`. O agente cataloga e preenche.

- ✅ Catálogo completo: `tools/monstergen/CATALOG.md` (42 charas, IDs 2–43; arquivo ILM/ANM, partes, ossos e pais, número de keyframes e mapas onde cada um aparece). Gerado por `monstergen/catalog.py` a partir do disco.
- ✅ Pipeline genérico para esqueleto não humanoide: modo **SH_RIG** em `pc_skin_chara.c` (até 64 ossos, juntas `SH_BONE_<nn>` = osso do jogo, IBMs exatos, sem retarget; a animação PSX dirige a malha direto). Chave `chara_rig_models` (padrão 0) + `allow_loose_files = 1`. Convenção e comandos: `tools/monstergen/README.md`.
- ✅ Correção junto: monstros do pool global (`global_chara_pool = 1`, o padrão) ficam fora de `charaModels[]`, e o skin não os achava. Agora busca também em `registeredCharaModels[]`.
- ✅ Groaner (`DOG.glb`, rodada 2b): criatura original "cão oco" (caixa torácica funda, espinhos ósseos, garras, couro escuro com veias e feridas). 60k tris, 22 ossos, albedo 2K + normal/ORM 1K (PNG), 11 MB. Testado em jogo: anda, dá o bote, cai e pega no Harry na escala certa. Prints: `qa/monstros2/DOG_original/` (`jogo_run4_crops.jpg`, `jogo_run5_crops.jpg`, `shot_17.png`, `shot_24.png`, renders). Ressalva: ancas um pouco redondas e um calombo na base da cauda. O DOG do Codex (rodada 2, esculpido sobre a malha do disco, ou seja, recriação do design) está em `qa/monstros2/backup/DOG_codex_1421.glb`, e `qa/monstros2/DOG/` são as evidências dele.
- ✅ Air Screamer (`BIRD.glb`): criatura original "planador carniceiro" (asas de membrana com 3 dedos e borda rasgada, bico longo serrilhado, pernas de garra). 70k tris, 16 ossos, 9 MB. Voa, mergulha e dobra as asas na animação original. Prints: `qa/monstros2/BIRD_original/` (`jogo_crops.jpg`, `shot_16.png`, `shot_26.png`, renders). Ressalva: não tenho close nítido da cabeça em jogo.
- ✅ Stalker (`CLD2.glb`): criatura original "homúnculo de cinza" (criança magra de carvão com fissuras em brasa, dedos longos em garra). 50k tris, 15 ossos, 9 MB. Anda, ergue os braços no ataque e tem altura de criança ao lado do Harry. Prints: `qa/monstros2/CLD2_original/` (`jogo_crops.jpg`, `shot_30.png`, `shot_44.png`, renders). Ressalva: a cabeça ainda é lisa demais, e de longe a figura lembra um boneco. Grey Child (CLD3) e Mumbler (CLD4) usam o mesmo `CLD2.ANM`, mas o arquivo é outro, então **não** estão cobertos.
- ✅ `chara_rig_models = 1` em `pc_port/config.cfg` e `pc_port/build/config.cfg`. O Codex ligou sem validar; ficou ligado porque os três modelos acima passaram. Sem GLB em `load/CHARA/`, o monstro continua com a malha PSX (nada muda para os outros).
- 🟡 Desempenho: em jogo medi de 9 a 24 fps, com vários `SilentHillPC` de outros agentes rodando ao mesmo tempo na máquina. Não isolei o custo dos GLBs; vale medir sozinho. São 29 MB no total, bem abaixo de `world_mesh_budget_mb = 768`.
- ⬜ Faltam, na ordem do pedido: Larval Stalker (CLD1), Creeper (COC), Puppet Nurse (PRS), Romper (JACK), Floatstinger (MTH), Hanged Scratcher (SLT), Split Head (FAT), Bloodsucker (ROD), Incubus (BOS), MonsterCybil (MSB), além de Grey Child/Mumbler, NightFlutter e Wormhead. O pipeline está pronto: basta um design novo em `monstergen/designs.py` (README). Todos ficam com a malha PSX até lá.
- Fontes de modelo (pedido da rodada 2b): (a) fan models e modelos de remakes **não usados**, porque recriam os designs da Konami (e a licença de fan art é incerta); (b) CC0/CC-BY genéricos **não usados**, porque nenhum encaixa no esqueleto do jogo sem retarget, e a modelagem própria ficou melhor; (c) usada: modelagem própria por SDF + OpenVDB no Blender. Nada foi baixado.
- ✅ Licenças: `tools/monstergen/CREDITS.md`. Nada baixado; malha e texturas procedurais originais; nada gerado no git. Sem geração de imagem por IA.
- Nota de conteúdo: não recriei os designs da Konami. Isso exclui remodelar os monstros ou NPCs, baixar fan models e ripar de outros jogos. Os substitutos são criaturas originais montadas sobre o esqueleto do jogo. Para usar um modelo próprio, siga a convenção SH_RIG do README.
- Teste determinístico de monstro (sandbox): `randomizer = 1` + `gamedata/scripts/map2_s04.lua`, com `on_update` chamando `rando.spawn_monster(ID, x*4096, z*4096, 3)` perto de (-20, 16) (2 = Air Screamer, 4 = Groaner, 7 = Stalker). `control_style = classic` dá câmera melhor para o print. Atenção: na receita do topo, `1000` é **Triângulo** (abre o mapa); Cima é `0010`.

## 8. HUD, menus, fontes  (dono: agente HUD)

- ✅ Inventário do que é desenhado (HUD, inventário, pausa, opções, salvar, mapa, título, legendas, fontes) — `tools/HUD_AUDIT.md`; prints em `build/gamedata/qa/hud/`. Lacunas listadas lá (salvar/memo/game over/créditos/brilho não capturados)
- ✅ Título `TITLE_E` em alta resolução (2560x1920, `tools/hud/hud_tim_upscale.py`), instalado em `build/gamedata/load/TIM`: antes/depois em `qa/hud/cmp_01_title.png`
- ✅ TIMs de UI escalados e **vistos em jogo** (prints em `build/gamedata/qa/hud2/`): KONAMI/KCET (`work/boot1_sheet.png`), GAME OVER + TIPS (`work/go2_sheet.png`, via `PSYX_CMD_AT "24:KILL"` e X), salvar (`work/sv_sheet.png`), brilho (`brt_antes/depois/texto_t13.png`), Controles. Texto fino (NO_MEMCD/NO_BLOCK/OP_BRT/OPTION2/SCENE2) usa bicúbica x6 + curva (`hud_tim_upscale.py` `text_upscale`); TIPS/CONTINUE ficam no upscaler neural (a curva engrossa serifas finas)
- ❓ TIPS_J*, COMESOON/COMING2/STILL, OPTION2/SCENE2/CONTINUE em jogo, NO_BLOCK/NO_BLK_E: sem print. NO_MEMCD é inalcançável no PC (cartão 0 sempre presente em `libapi.c`); NO_BLK_E exige cartão 0 com 15 blocos de outro jogo e cartão 8 ausente/cheio
- ✅ 4K/ZH/RU/JA/ultrawide: glifos HD ok na tela Controles. Prints `ctl_4k_ja_ultrawide.png` (janela 3440x1352, limite do monitor; 4K fullscreen real não testado) e `ctl_zh_ru_sheet.png` (RU tem menu russo localizado; ZH/JA mantêm rótulos em inglês). AR sem `ar.lang` no gamedata: não testável
- 🟡 Menus OPTION/SAVELOAD/mapa/memos já eram HD (mod); texto HD (TTF 7x, russo ok) nítido em 1080p
- ✅ Layout 16:9 e ultrawide 2560x1080: menus em 4:3 centralizado, minimapa na borda, nada esticado (`before/ultrawide/`)
- ✅ Glifos de botão da tela Controles redesenhados em vetor: `tools/hud/build_input_glyphs_hd.py` gera `build/gamedata/icons/input_glyphs_hd.png` (2048x4096, mesmo layout do atlas Kenney); `pc_input_glyphs_apply.c` registra o atlas HD (mip+linear) e cai no 1x se ausente. TAB/SHIFT legíveis, cores corretas nos 5 conjuntos (PS clássico/moderno, Xbox, Nintendo, Steam/Deck). Antes/depois: `hud2_glifos_antes_depois_1080p.png`, `ctl_sets_v2.png`. **Precisa recompilar `build/`** para o jogo do usuário usar o atlas
- ✅ JA: barra inferior do inventário corrigida (`item_screens_3.c`: `Pc_LangSjisActive()` + `Pc_JpnInventoryLabel`, a tabela compartilhada transformava "Exit" na frase do modo Opções). Antes `qa/hud/lang_ja_t17.png`, depois `qa/hud2/work/ja_inv_t24.png` (オプション/戻る/マップ sem sobreposição). **Precisa recompilar**
- ❓ Setas "BRIGHTNESS◀100" da tela de brilho encostam no rótulo (layout do port, não tratado) — visto em `work/m_sheet.png`
- ❓ Item pego (caixa de coleta): `GIVE` não abre a UI; em map2_s00 o intro (café 5to2) bloqueia o controle por ~60 s e em map1_s00 o `TP` não reposicionou a câmera (`work/pk1_sheet.png`), então não deu para chegar a um item. Precisa de `TP` que também reposicione a câmera, ou andar de verdade
- ❓ Memo (`GIVE NOTETOSCHOOL` + examinar no inventário): não tentado
- ❓ FONT24 (créditos): sem gatilho; `CREDITS`/`ABOUT` do console são os créditos do port, não o rolo do jogo
- 🔧 Ferramentas novas: `tools/hud/shoot.py` (lança num sandbox, `--cfg`, `--pad`, `--cmd`, print só do PID), sandbox `build/qa-hud2` com `ovl.sh` (liga/desliga override por arquivo) e `setsave.sh none|cards` (cópias dos saves; nunca os reais)
- ❓ Kerning largo ("CONT INUE", título) é por desenho: avanços originais preservados

## 9. Áudio  (dono: agente ÁUDIO)

- ✅ Auditoria do pipeline atual (SPU por software, XA, SFX, reverb, espacialização, 92 VABs/1.183 amostras e 103 XAs do disco medidos objetivamente em `tools/AUDIO_AUDIT.md`)
- ✅ Interpolação de maior qualidade, reverb de alta taxa calibrado e dither: `spu_renderer = modern` (sinc 64/128 taps, 352,8 kHz F32), `modern_reverb_match = 1` (corrige queda de −14,8..−24,7 dB do FDN para −0,8..−1,1 dB vs PSX), `IdealReverb` smooth upsample (−14,2 dB imagens >22 kHz), `reverb_scale` funcional no Software SPU, `SPUSpatial` com `lrintf` + TPDF dither (−26 dB THD / +21,6 dB SFDR @ −60 dBFS) — validado nas 7 suítes PsyCross e no sandbox `qa-audio` (352,8 kHz F32 e HRTF)
- ✅ Limitador transparente (`high_precision_clip`/`modern_clip = limiter`: 0,0001% THD abaixo de −1 dBFS, 0,085% em +3 dBFS vs 13,37% hard / 11,28% `soft`, erro estéreo 0,000 dB), de-click (`audio_declick = 1`: −14,9 dB em voice stealing, −7,6 dB na emenda de `SND/N.VAB #005`) e remoção do resample linear destrutivo em `xa_wav.c` (+40 dB SFDR em WAV 48 kHz) — tudo atrás de config com defaults conservadores (`authentic` bit-exact preservado)
- 🟡 Mix/loudness consistente: calibração wet/dry (`modern_reverb_match` + `reverb_scale`) e proteção contra picos (`limiter`) medidos; ajuste final de balanço subjetivo XA × BGM × SFX (XA no disco é ~6–8 dB abaixo da BGM e `config.cfg` atual tem `xa_volume = 0.562`) depende de confirmação auditiva do usuário (`AUDIO_AUDIT.md` seção 6)
- 🟡 SFX e música em qualidade superior onde existir fonte melhor: nenhum asset externo sem licença clara foi adicionado; mantém trilha/SFX originais reconstruídos sem perdas e `xa_wav.c`/`pc_sfx_override.c` prontos para packs licenciados

## 10. Desempenho e estabilidade

- ✅ Contador de FPS ligado (`fps_display = 2`, canto superior direito) em `config.cfg` e `build/config.cfg`.
- ⬜ **META 60 FPS** (pedido do usuário, rodar DEPOIS que as frentes de implementação terminarem): o jogo é PSX 30 fps nativo (`fps_cap`, `frame_interp`/`frame_interp_fps` já existem e exigem PGXP). Agente de desempenho: medir custo por passe (mundo, itens, monstros, SSAO, bloom, AA, áudio) com máquina livre, otimizar CPU/GPU, definir perfil Alto/Ultra com 60 fps estáveis no M4 (1080p e 1440p), avaliar interpolação de quadros vs lógica a 60, vsync.

- 🟡 Rua em ~30 fps nativos com tudo ligado, pior quadro ~50 ms; pico de 38 trechos residentes >1 GB de textura
- 🟡 **Medição QA 13/12 (3 mapas externos, 120 s correndo, e 300 s em um deles; `tools/qa/tour.py soak`)**. Máquina com 24 GB e ~8 de 9 GB de swap já em uso (vários agentes). Use o **footprint** (`footprint -p`), não o RSS: sob pressão de memória o RSS despenca (map4_s06 caiu de 3,9 GB para 0,9 GB em 10 s com os mesmos 25 trechos residentes).

| mapa | footprint pico | trechos residentes (pico) | decodificados / evicts | fps (pior quadro) | tendência após 60 s |
|---|---|---|---|---|---|
| map2_s00 (rua do café, correndo) | **6,8 GB** | **56** | 66 / 43 | 29,7 (283 ms) | 6552→6146 MB: estável, cai quando o evict derruba de 50 para 42 trechos |
| map2_s02 (Central SH, 120 s) | 4,6 GB | 27 | 27 / 0 | 35,8 (411 ms) | +108 MB/min |
| map2_s02 (300 s) | 5,2 GB | 29 | 29 / 20 | 39,1 (253 ms) | 4796 MB aos 61 s → 5155 MB aos 280 s (≈ +65 MB/min) com 27–29 trechos fixos e 510–525 texturas fixas |
| map4_s06 (rua "não usada") | 4,9 GB | 27 | 27 / 8 | 38,8 (257 ms) | 4797→4850 MB: estável |

  - O pico de residentes na rua é **56**, não 38 (a nota antiga era de uma caminhada mais curta); ~90–110 MB de footprint por trecho (base do jogo ~1,6 GB). 6,8 GB de footprint de um jogo só é arriscado nesta máquina.
  - **Vazamento suspeito:** `map2_s02` cresce ~65 MB/min sem mudar o número de trechos nem de texturas (RSS e footprint), com 20 evicts/reloads no caminho: indica memória que não volta após decode/evict (heap do decoder de PNG/GLB ou buffers GL). Precisa de soak de 10+ min e de um contador de bytes por alocador no `pc_world_mesh.c` para confirmar. `map2_s00` e `map4_s06` não crescem depois do platô.
  - Interiores: footprint de 0,7–1,5 GB (RSS), fps 25–54 sem sinal de vazamento nas rodadas de 75 s.
  - Os trechos de "mapas não usados" (`map4_s00`, `map4_s06`, `map2_s03`) carregam a rua inteira (4–5 GB) sem necessidade.
- **Agente ESTABILIDADE (13/12, `build-estab`, prints e amostras em `build/gamedata/qa/estab/`).** Medição de footprint por `proc_pid_rusage` (o `footprint -p` travou na máquina). Soaks com God mode ligado pelo pad (Pause → Quick Menu → Cheats), senão o Harry morre em ~2 min e o soak mede a tela de GAME OVER. Antes e depois rodaram juntos, nas mesmas condições (por isso o fps absoluto é baixo).
  - ✅ **Memória (A)** — `map2_s00`, 5 min correndo: footprint pico **6,76 GB → 3,46 GB**, residentes pico **61 → 41**, fps 29,0 → 28,3, pior quadro 250 → 267 ms. Causa: ~110 MB por trecho em RGBA8 (o driver Apple GL guarda cópia CPU de cada textura: 2048² RGBA8+mips = 44,6 MB medidos). Correção em `pc_world_mesh.c` + `pc_bc_encode.c`: base e ORM comprimidos em BC1/BC3 no worker (S3TC é o único formato comprimido do GL 4.1 Metal no M4; BC7/BPTC não existe), normais seguem RGBA8 (BC1 dava 4,7° de erro médio); orçamento por bytes (`world_mesh_budget_mb = 768`) e teto de trechos (`world_mesh_max_chunks = 40`) com evict LRU só de trecho fora de vista há 2 s. Sem perda visível: `artefatos/textura_rgba8_esq_bc_dir_map2_s02.png`. Mip/downscale por distância não foi feito (os mips já existem; o ganho ficou na compressão).
  - ✅ **Vazamento (B)** — `map2_s02`, 10,5 min: antes oscila 3,0–4,8 GB e termina em 4,4 GB; depois fica em 2,0–2,7 GB e termina em 2,0 GB (de 315 s a 616 s: 3,8 → 4,4 GB antes, 2,35 → 2,02 GB depois). Causa (malloc_history): os buffers de vértice/índice de cada slot de draw (`s_draws[2][4096]`) só cresciam até o maior desenho que já passou por aquele slot — 663 MB vivos em 4 min. Correção: crescimento geométrico e `Wm_TrimDraws` por quadro devolve o excesso. Ressalva: o Harry ficou preso numa parede em parte do soak (prints `leak_*_map2_s02/`).
  - ✅ **Crash (D)** — o das 11:51 era um sandbox sem a pasta `maps/`: o mapa caía no header stub, cujos callbacks são NULL, e `GameBoot_InGameInit` saltava para 0. Em build com mapas em DLL, módulo ausente agora para com mensagem clara (`map_overlay_loader.c`, `SH_MAP_DLLS` no CMake). O das 11:45 não tem mais .ips; não reproduziu no tour de 43 mapas nem nos soaks.
  - ✅ **IPD-RELOC (C)** — a lista de ordem de modelos de alguns trechos (Resort Otherworld, píer, Nowhere) ficava dentro da área que o header de 64 bits sobrescreve; agora é copiada antes (`ipd_reformat.c`). O aviso sumiu nos 3 mapas; no ponto inicial de `map6_s02` não há diferença visível de geometria (com e sem world_mesh: `artefatos/ipd_map6_s02_*`).
  - ✅ (corrigido pelo agente PÓS, ver seção 1) **Faixa escura embaixo (~30 px) e listras verticais nas paredes (C)** — as duas vêm do **SSAO** (`ssao=0` remove as duas; tudo o mais ligado não muda nada; `vol_fog=0` acentua a faixa). O mapa de AO isolado (`artefatos/ssao_mapa_debug_map2_s02.png`) mostra a profundidade reconstruída em degraus (terraços horizontais no chão, verticais nas paredes) e o AO lendo normais erradas nas quinas; não é o ruído de rotação (trocar por padrão 3×3 não mudou) nem profundidade 0 (testado e revertido). As faixas pretas verticais de `map4_s03`/`map6_s03`/`map6_s04` têm o mesmo padrão. Não corrigido: é do agente LUZ (`PsyX_modernpost.inc`).
  - 🟡 **Chão laranja estourado de `map6_s02` (C)** — vem da textura do GLB do trecho (com `world_mesh=0` o chão original é escuro); é do agente TEXTURAS.
  - ✅ **Aviso `GLD_TEXTURE_INDEX_2D_ARRAY … zero texture` (C)** — inofensivo: aparece antes de o array do pool existir (`[POOLARRAY] on` vem depois) e nenhum prim amostra a unidade 6 antes disso.
- ⬜ Orçamento por efeito (SSAO, bloom, sombras, AA) medido com A/B limpo, sem contar carga de mapa. Agora há uma linha `[POST]` no log com ms de GPU por passe (ao/light/fog/bloom/grade/aa), média a cada 300 quadros. Medido pelo agente PÓS com 2 a 3 jogos dividindo a GPU (não serve como orçamento): AO 1,5–3,9, névoa 2,2–5,2, bloom 1,0–5,6, AA 0,3–1,5, grade 0,8–1,5 ms. A meta de ≤ 3 ms de pós total a 1080p **não foi verificada** e precisa de máquina livre. A névoa (64 passos) é o maior custo.
- 🟡 Verificar vazamento/pico de VRAM andando pelos 43 mapas: tour completo feito (nenhum travou, nenhum `reject`; pico de RSS por mapa em `tour/20261213_baseline/report.md`), soak de VRAM/RAM só nos 3 externos acima; falta soak longo dos interiores e medição de VRAM da GPU (hoje só footprint do processo)
- ⬜ Perfil "Ultra / Alto / Médio" em `config.cfg` com defaults seguros

## 11. Decisões em aberto com o usuário

- ✅ INTEGRAÇÃO 1 (13/12 13h): `pc_port/build` recompilado com tudo (correção de amostragem das malhas novas, alpha-to-coverage, pós-AA, áudio). Ligados em `config.cfg` e `build/config.cfg` (backup: `build/config.cfg.bak-integracao`): `alpha_to_coverage=1`, `post_aa=1`, `spu_renderer=modern`, `modern_clip=limiter`, `modern_dither=tpdf`, `audio_declick=1`, `modern_reverb_match=1`, `audio_rate=auto`. Mantidos DESLIGADOS: `contact_shadows`, `ssgi` (sem ganho visível), `chara_rig_models` (Groaner cru). Pendente: orçamento de memória (agente ESTABILIDADE).

- ✅ DECIDIDO (13/12): tudo que estiver verificado e funcionando fica LIGADO por padrão em `pc_port/config.cfg` e no `pc_port/build/config.cfg` do usuário. Integração final: quando os agentes terminarem, recompilar `pc_port/build` uma vez, ligar as chaves validadas (áudio: `spu_renderer=modern`, `modern_clip=limiter`, `modern_dither=tpdf`, `audio_declick=1`, `modern_reverb_match=1`, `audio_rate=auto`), rodar smoke test. O que não passou na verificação fica desligado e listado aqui.

- Commit em `hq-world-map0`? (separado por tema?) — sem resposta
- Manter o clamp de MSAA no PsyCross? (recomendado manter)
- Remover a peça ruim `THR0002F.p01 0_0_127_63`? (recomendado remover)

## 12. Registro de delegação

| Agente | Modelo | Escopo | Estado |
|---|---|---|---|
| Motor (mundo/itens) | Opus 5.5 | `pc_world_mesh`, `pc_world_item` | ✅ entregue |
| Itens | Kimi K3.1 Pro | 75 GLBs | ✅ entregue |
| Mapa | Gemini 4 Neon | 473 GLBs de mapa | ✅ entregue |
| Texturas exteriores | Gemini | atlas 2K PBR | 🟡 cota esgotada |
| Texturas interiores | Codex → Opus | 47 texturas | 🟡 cobre ~9% |
| Instalador de peças | Sonnet 5.5 | 17 regiões | ✅ entregue |
| LUZ | Opus 5.5 | seção 1 | 🔧 iniciado 13/12 11h |
| AA | Opus 5.5 | seção 2 | 🟡 entregue 13/12 (TAA descartado; A/B de custo do A2C a refazer com máquina livre) |
| TEXTURAS | Opus 5.5 | seção 3 | 🔧 iniciado 13/12 11h |
| MONSTROS | Opus 5.5 | seções 6–7 | 🔧 iniciado 13/12 11h |
| HUD | Sonnet 5.5 | seção 8 | 🔧 iniciado 13/12 11h |
| ÁUDIO | Gemini 4 Neon | seção 9 | 🔧 iniciado 13/12 11h |
| QA/COBERTURA | Sonnet 5.5 | seção 4 e 10 | 🔧 iniciado 13/12 11h |
| ESTABILIDADE | Opus 5.5 | memória, vazamento, IPD-RELOC, crash | ✅ entregue (SSAO ficou para PÓS) |
| PÓS-PROCESSO | Opus 5.5 | SSAO sem faixas, HDR, tone mapping, dither | ✅ entregue (`qa/pos/RELATORIO.md`); HDR/dither ficam desligados |
| MONSTROS 2 | Codex gpt-6.3-astra | modelos fiéis, Groaner refeito, demais monstros | 🔧 13/12 14h |
| TEXTURAS IA | Codex gpt-6.3-astra | 13 atlas exteriores, interiores lote 2, ER_BUS | 🔧 13/12 14h |
| ITENS 2 | OpenCode Kimi K3.1 Pro | armas na mão, inventário, coleta | 🔧 13/12 14h |
| HUD 2 / 2b | OpenCode Qwen3.8 Max → Claude | glifos vetoriais, JA, telas restantes | ✅ glifos/JA/4K-ZH-RU-UW; ❓ pickup, memo, créditos, NO_BLK_E |
| PRIMEIRA PESSOA | Opus 5.5 | seção 13 | 🟡 entregue 13/12 (pegar item e item do Quick Menu sem teste automático) |
| PEGADA 2 | Opus 5.5 | seção 14 (`tools/GRIP.md`) | 🟡 entregue 13/12 (coleta ✅; armas sem regressão, ganho sutil; TPS e FPS sem teste) |

## 13. Primeira pessoa  (dono: agente PRIMEIRA PESSOA)

Detalhes, chaves e o que já existia antes: `tools/FIRST_PERSON.md`. Prints: `build/gamedata/qa/fps/` (`00_resumo.jpg`; brutos e logs em `raw/`). A câmera FPS já existia (estilo `fps` do F9); esta seção cobre o polimento.

- ✅ Ligar/desligar: `first_person = 0|1` (padrão 0), atalho `key_first_person` (padrão F7), console `firstperson`/`fp`. OTS → FPS → OTS → FPS sem glitch (`13`, `14`, `15`). O F7 foi visto ao vivo uma vez; a injeção de tecla sintética no macOS é instável (o F9 antigo também não passa por ela), por isso a volta foi provada pelo console, que chama a mesma função.
- ⬜ Item "First Person" no topo da página Controles do Quick Menu: compilado, não navegado em teste automático.
- ✅ Rua `map2_s00` (`01`, `16`) e mira com pistola visível (`02`): ao mirar, o olho desce até 24 cm em direção à mão da arma (só câmera; raio do tiro, pose, hitbox e tempo seguem os do jogo).
- ✅ Interior do hospital `map3_s00` sem arma (`06`). Corrigido: no primeiro quadro após carregar, o osso da cabeça ainda lia (0,0,0) e semeava a referência de balanço com a distância do mapa até a origem; o olho ia ~141 m para fora da sala e levava dezenas de segundos para voltar (`05` = antes).
- ✅ Corredor escuro `map3_s04` com lanterna saindo da câmera (`07`), mirando (`09`), golpe de faca com mão e lâmina na vista (`10`). Corrigido: a pistola GLB projetava uma silhueta preta enorme com a lanterna (`08` = antes); o item na mão voltou a não projetar sombra, como no caminho stock.
- ✅ Pausa e inventário em FPS sem o interior da cabeça; volta ao jogo limpa (`03`, `04`, `16`).
- ✅ Porta: encostar e X abre (`map3_s00` → `map3_s01`), olho no lugar já na chegada (`11`, `12`).
- ⬜ Pegar item: o kit de `map3_s00` fica atrás do balcão e o gatilho é um OBB de 0,5 m; o roteiro automático (TP + X) não chegou nele. O alcance de coleta é o do original, de propósito.
- 🟡 Corpo: cabeça, tronco e ombros escondidos; olhando para baixo aparecem mãos e pernas (`13`). Não há view model separado: a arma é a do próprio Harry (encaixe do PEGADA). Em repouso ela fica abaixo do quadro e aparece ao mirar ou golpear.
- ⬜ Gamepad (stick direito) e mouse físico: não testados aqui (a automação só injeta botões PSX). O mouse look e os limites de pitch (±82°) já existiam.
- ⬜ Near clip, z-fighting e SSAO com as malhas novas encostando na parede: nada de errado nos prints acima, mas sem teste dirigido.
- ⬜ Head bob opcional: não implementado; o olho já acompanha o balanço do osso da cabeça.

## 14. Pegada e animação de itens  (dono: agente PEGADA 2)

Detalhes e receita: `tools/GRIP.md`. Prints: `build/gamedata/qa/grip/` (`*_antes_depois.jpg` = esquerda `natural_grip = 0`, direita `1`; `*_sequencia.jpg` = o gesto inteiro). Chave `natural_grip = 0|1`, ligada em `config.cfg`. Só pose e desenho: tempo da coleta, mira, raio do tiro e hitbox são os do jogo.

- ✅ Coleta no chão (kit de primeiros socorros da rua, `map2_s00`, 4 cm): agacha com as pernas, olha, a mão esquerda chega ao kit, o kit sobe na mão e vai ao bolso (`chao_sequencia.jpg`, `chao_antes_depois.jpg`).
- ✅ Coleta em balcão (kit do hospital, `map3_s00`, 45 cm): flexiona, inclina o tronco, mão esquerda no kit, kit fica no lugar até a pegada e depois segue a palma (`mesa_sequencia.jpg`, `mesa_antes_depois.jpg`). A mão direita continua com a pistola.
- ✅ Coleta na parede (mapa do hospital no quadro, 1,56 m): o gesto espera a tela do mapa fechar e o fade terminar, depois a mão sobe até o quadro (`parede_sequencia.jpg`, `parede_antes_depois.jpg`). Não há cópia do papel na mão: a malha `MAP_HIDE` fica a metros da própria origem.
- 🟡 Coleta em capô de carro (bebida, 1,08 m): o gatilho e o gesto rodaram (log `reach … done`), mas a câmera clássica da rua não mostrou o Harry. Sem print.
- 🟡 Armas: pistola, rifle, espingarda, faca e cano trocam e miram com a camada ligada sem regressão (`armas_antes_depois.jpg`, `branca_antes_depois.jpg`). Curvatura de dedos por arma, respiração, recuo e apoio da mão esquerda na mira do rifle/espingarda existem, mas a diferença no print é pequena. Apoio no guarda-mão via `Pc_WorldItem_HeldSupport` ainda não ligado (HANDOFF "ARMAS").
- ✅ Lanterna presa ao peito, no ponto de onde sai a luz do jogo (`parede_antes_depois.jpg`, `mesa_sequencia.jpg`).
- ✅ Rádio: saía da silhueta ao lado do quadril, como um objeto vermelho solto (quadro `16200` de `armas_on`, antes da correção). Agora fica no bolso da frente do casaco, sem nada para fora do corpo (`branca_on`).
- ⬜ Coleta com `control_style = tps`: X não disparou a coleta nos roteiros automáticos; toda a validação usou `classic`.
- ⬜ Primeira pessoa: a camada some com `g_PcFpsCam` (acessórios) e a arma continua passando por `Pc_GripBone`; sem print dedicado.
