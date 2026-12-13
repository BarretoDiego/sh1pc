# Auditoria de HUD, menus e fontes

Agente HUD · branch `hq-world-map0` · Mac M4, SDL2 + OpenGL.
Prints em `pc_port/build/gamedata/qa/hud/` (não versionado). Sandbox de teste: `pc_port/build/qa-hud` + binário de `pc_port/build-hud`.

Legenda de estado: **HD** = já era alta resolução (mod/TTF/primitivas) · **↑** = melhorado por mim · **—** = não mexi · **🐞** = bug/defeito encontrado.

## 1. Como a UI é desenhada

| Caminho | Resolução | Observação |
|---|---|---|
| Primitivas do PSX (barras azuis de Status/Equipment/Command, molduras, setas) | Independente da resolução | Já nítidas. |
| TIM do disco → VRAM → quad | Nativa do TIM (ex.: 320x480) | Pixelada, a menos que exista override `gamedata/load/<DIR>/<NOME>.png\|dds`. |
| Override HD (`hires_override.c` + `dds_load.c`) | Qualquer tamanho | Registrado sobre o retângulo VRAM original; o jogo escala sobre a área original. Tamanho não nativo ganha mipmap + filtro linear. |
| Fonte HD (`hd_font=1`, `default_font=Tinos-Regular.ttf`) | Atlas Latino a 7x (altura da janela × 3/480, limitado a 4..12) | Mantém os avanços ORIGINAIS das letras: linhas nunca mudam de tamanho. |
| Texto TTF direto (`pc_ttf_text.c`) | Resolução da janela | Só quando o atlas não tem células latinas (árabe etc.). |
| Painéis do port (Quick Options/F9, toasts, minimapa) | Resolução da janela, TTF Oswald | Ancorados à borda da janela; Quick Options é desenhado depois do minimapa (fica por cima, de propósito). |
| Glifos de botão (atlas Kenney) | 256x512 (16x16 por célula) | Pixel-art. Ver 3.1. |

## 2. Inventário de elementos 2D

| Elemento | Fonte | Estado |
|---|---|---|
| Título (`TITLE_E`, JP `TITLE`) | `TIM/TITLE_E` 320x480 8bpp (mostrado em 4:3, pixels 2:1) | ↑ upscale 2560x1920 (modelo `general` + 2x Lanczos horizontal). Restam halo pictórico leve na área clara e "KONAMI" borrado na linha de copyright. |
| Logo KONAMI (boot) | `1ST/KONAMI` 384x384 4bpp | ↑ override registrado no log; **sem print** da tela (a captura pega só o aviso de imagens violentas). |
| Logo KCET | `1ST/KONAMI2` 416x160 | ↑ (instalado, não visto em tela). |
| Avisos de memory card (`NO_MEMCD`, `NO_MCD_E`, `NO_BLOCK`, `NO_BLK_E`) | `TIM/*` | ↑ bordas mais limpas, layout preservado (conferido em recortes); não disparado em jogo. |
| Dicas (`TIPS_E01..15`, `TIPS_J01..15`) | `TIM/*` | ↑ idem; não disparado em jogo. |
| `CONTINUE`, `COMESOON`, `COMING2`, `OP_BRT`, `OP_BRT_E`, `OPTION2`, `STILL`, `SCENE2` | `TIM/*` | ↑ instalados; não disparados em jogo. |
| Menu de Opções (`OPTION`), Salvar/Carregar (`SAVELOAD`), `HERO_PIC`, `SCORE`, `KEYMAP` | `load/TIM/*.dds` (mod HD ~1448x1086) | HD — já. |
| Mapa de papel (`MP_*`) e `MR_*`, memos, portas | PNG 3200x4800 / DDS | HD — já. |
| Retrato do status | `HERO_PIC` / `ITEM/HEROPIC2.dds` | HD. Duas partes com vão: é igual ao vanilla (conferido com `allow_loose_files=0`), não é bug. |
| Itens do inventário | Modelos 3D (GLB do agente de itens) | — (fora do meu escopo). |
| Texto: inventário, pausa, opções, legendas, créditos de título | Atlas TTF 7x | HD. Russo (atlas cirílico) também nítido. |
| Pausa do port (PAUSED/CONTINUE/QUICK MENU/SAVE/LOAD/OPTION/EXIT) | Fonte do jogo (atlas HD) | HD. |
| Créditos | `FONT24` 256x256 (bitmap 24px) via `credits_init.c` | — (candidato; tela não alcançável por gatilho conhecido, ver 4). |
| `FONT8`, `FONT8NOC` | bitmap 8px | — (uso só em debug/JP). |
| `ENBAN`, `BG_ETC`, `TV1-3`, `MUSHI` | efeitos/fundos | — (multi-linha de CLUT, ou efeito; pulei). |
| Glifos da tela Controles | atlas Kenney 256x512 | — pixel-art 16 px, legível mas serrilhado. Upscale testado e **rejeitado** (ver 3.1). |

## 3. Mudanças feitas

### 3.1 Atlas de glifos: tentativa rejeitada
Testei um atlas 4x (1024x2048) com um loader que aceitava múltiplos de 256x512 (compilado em `build-hud`, `[GLYPHS] atlas registered` confirmado). Resultado em print (`after/03_controls_REJECTED_blurry_compare.png`):
- Upscale neural (`general`): rótulos "TAB"/"SHIFT" viraram ilegíveis e as cores dos botões mudaram (A verde → amarelo/azul, B vermelho → laranja).
- Upscale suave (8x nearest + gaussiana + Lanczos): legível, mas lavado e borrado; pior que o pixel-art nítido original.

Reverti a mudança no loader (`git checkout` de `pc_input_glyphs_apply.c`) e removi o atlas do sandbox. O caminho certo é **recriar** os glifos em vetor/alta resolução (previsto no briefing), não escalar o pixel-art. Fica ⬜.

### 3.2 `pc_port/tools/hud/hud_tim_upscale.py` (ferramenta versionável)
Lê TIMs do disco (`sh_disc.Disc`), decodifica (`tim2png.decode_tim`), escala com `upscale.cached_upscale` (modelo `general`: bordas limpas em logo/texto; `ultrasharp` adiciona ruído) e grava `<out>/<DIR>/<NOME>.png`. `TITLE_E`/`TITLE` recebem 2x Lanczos horizontal extra. Pula TIMs com mais de uma linha de CLUT. Flags: `--disc --out --model --only --uninstall`.

```
build/texup/venv/bin/python -I tools/hud/hud_tim_upscale.py \
  --disc "build/gamedata/Silent Hill (USA).bin" --out build/qa-hud/gamedata/load
```
44 PNGs em ~15 s. Instalados em `build/gamedata/load/{TIM,1ST}` (não versionado; nenhum destes arquivos existia antes). Remover: `--uninstall --out build/gamedata/load`. Só `TITLE_E` tem print de antes/depois; o resto usa o mesmo mecanismo mas não foi visto em tela.

## 4. Achados (❓/🐞)

1. **Glifos de botão pequenos/pixelados** (Kenney 16 px). Upscale automático piora (ver 3.1); precisa de recriação em vetor. Aberto.
2. 🐞 **JA, barra inferior do inventário**: "Exit" vira o texto longo "オプションモードを終了します" (`lang_jpn_menu.inc` linha 66: `{ "Exit", 0, 0x0004, 28 }`) e "Option" fica em inglês: os dois se sobrepõem. A barra superior fica em inglês com `language=ja`. É problema do pacote de idioma (`lang_jpn_inv.inc` existe). **Não corrigido.**
3. **Kerning "CONT INUE"** no menu de pausa e espaçamento largo no menu do título: por desenho (avanços originais mantidos para o layout não mudar). Não alterei.
4. **FONT24 (créditos)**: bitmap 24 px, candidato a upscale; a tela de créditos não é alcançável por gatilho conhecido, então não instalei sem ver.
5. **Câmera presa atrás do Harry** depois da cena inicial em `map2_s00` (já estava no CHECKLIST) — bloqueou o teste de HUD na rua.
6. **Pistola nova (GLB)** aparece como bolha escura no slot Equipment — problema do agente de itens.
7. **Desempenho**: ~20 fps no sandbox, com os outros agentes carregando a máquina.

## 5. Layout 16:9 / ultrawide

`widescreen_mode=1`, `menu_pillarbox=1`: menus, mapa, inventário e título ficam em 4:3 centralizados com barras laterais pretas; a visão 3D é larga. Minimapa e painéis do port ancoram na borda da janela. Verificado a 2560x1080 (`uw_t*`): nada esticado. **Não testado:** 4K, outras proporções (21:9 puro, 32:9).

## 6. Não verificado

- Telas: salvar, caixas de memo/mensagem, pegar item, game over, créditos, brilho (OP_BRT), Opções do PC.
- Instalação em jogo de TIPS/CONTINUE/OP_BRT/COMESOON/NO_*: o mecanismo é o mesmo de `TITLE_E`/`KONAMI` (verificado), mas não vi essas telas.
- Idiomas ZH e AR (só testei EN, RU e JA).
- 4K.

## 7. Prints
`build/gamedata/qa/hud/before/` (antes) e `after/` (depois), mais `cmp_01_title.png` (lado a lado do título). Os prints soltos `*_t<seg>.png` na raiz são a série bruta da auditoria.
