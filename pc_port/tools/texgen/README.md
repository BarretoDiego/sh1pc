# texgen — Pipeline de Texturas Exteriores HQ (2K PBR por IA)

Pipeline local para inventariar, restaurar em 2K por IA (*image-to-image* preservando layout/UV) e derivar mapas PBR (`albedo`, `normal`, `roughness`, `ao`) para os exteriores da cidade de Silent Hill 1 (`THR*` / Old Silent Hill, mapa 0).

> **Aviso de uso pessoal e direitos autorais:** todas as texturas extraídas do disco do usuário (`Silent Hill (USA).bin`) e todas as saídas derivadas em `pc_port/build/gamedata/hqtex/exterior/` destinam-se **exclusivamente a uso pessoal local** e **nunca** devem entrar em caminhos versionados pelo Git. Nenhum dado pessoal do usuário é enviado a serviços externos.

---

## Ferramenta / Modelo de IA usado

- **Geração/edição de imagem por IA:** subagente nativo `image-generator` do harness Antigravity (**Nano Banana**, modo *image-to-image* com a textura PS1 original extraída do disco como referência direta).
- **Resolução nativa por chamada:** `1024×1024` (razão `1:1`). Para o atlas exterior de maior área em tela (`THR0001F.p04`, 44.486 m² em 114 chunks), o atlas `256×256` foi fatiado em **4 quadrantes exatos de `128×128`** (aproveitando o alinhamento power-of-two da página PS1, com apenas 1 cruzamento de borda em 5.265 primitivas), gerando `4 × 1024×1024` costurados em **`2048×2048` nativo de IA** sem interpolação.
- **Derivação PBR e pós-processamento:** Python 3 do sistema (`Pillow 13.0.0`) + Python 3.13 embutido do Blender 5.1.2 (`numpy 2.3.4`), sem instalação de pacotes adicionais.
  - **Calibração de luminosidade e balanço de cor:** aproxima suavemente a luminância média e a proporção de canais ao TIM original (75% luminância / 30% matiz), preservando a calibração de neblina e lanterna do motor.
  - **Preservação de alpha 8-bit:** quando o TIM original contém texels transparentes (`alpha == 0`), reconstrói a máscara de recorte em PNG RGBA8 compatível com `discard alpha < 0.5` do `hires_override.c` + *bleed* de RGB nas bordas para evitar halo nos mipmaps.
  - **Normal map (`normal.png`):** tangente espaço OpenGL (`+Y` para cima, compatível com glTF 2.0 e `hires_override.c`), derivado por gradiente Scharr multi-escala (1px / 3px / 8px) com força calibrada por classe de material.
  - **Roughness (`roughness.png`, L8 linear):** faixas físicas calibradas por classe (`asphalt` 0.72–0.96, `concrete` 0.70–0.95, `brick` 0.74–0.96, `wood` 0.65–0.92, `grass` 0.78–0.98, `metal` 0.38–0.88, `glass` 0.18–0.72).
  - **AO (`ao.png`, L8 linear):** oclusão de cavidades multi-raio (2px / 8px / 24px).

---

## Estrutura dos scripts (`pc_port/tools/texgen/`)

| Arquivo | Função |
|---|---|
| `inventory.py` | Lê `Silent Hill (USA).bin` com `python3 -I` (stdlib pura via `ipd2gltf.py`/`tim2png.py`), calcula área mundial por `(TIM, CLUT)` nos 128 chunks `THR*` e na vizinhança do spawn (`THRFF03 --neighbors 1`), salva PNGs originais e `inventory.json` em diretório *scratch* fora do Git. |
| `pbr_derive.py` + `_pbr_numpy_worker.py` | Monta saída 2K (imagem única ou 4 quadrantes 2×2), calibra luminância contra o original, preserva alpha de recorte do TIM, aplica blend seamless opcional, deriva `{albedo,normal,roughness,ao}.png` e gera tiras de QA lado a lado + grade `3×3` (para tileáveis). |
| `build_tiles.py` | Extrai recortes puros de superfícies homogêneas diretamente dos atlas 2K gerados por IA, aplica equalização de baixa frequência + blend cosseno deslocado (*half-offset*) para continuidade matemática nas bordas, e gera 5 conjuntos tileáveis `2048×2048` validados em grade `3×3`. |
| `build_index.py` | Gera `pc_port/build/gamedata/hqtex/exterior/index.json` com hashes SHA-256 dos originais e dos PNGs finais, métricas de QA (correlação estrutural 64×64, luminância antes/depois, delta de borda seamless) e fila pendente pós-cota. |

---

## Como reproduzir

### 1. Inventário e extração das referências (fora do Git)

```bash
SCRATCH=/tmp/sh1_texgen_scratch
python3 -I pc_port/tools/texgen/inventory.py \
  --disc "pc_port/build/gamedata/Silent Hill (USA).bin" \
  --out "$SCRATCH"
```

### 2. Geração por IA (*image-to-image*)

Passe cada PNG original em `$SCRATCH/originals/<ID>.png` (ou os 4 quadrantes `128×128` para atlas densos sem cruzamento de borda em `x=128`/`y=128`) ao gerador *image-to-image* (Nano Banana, `AspectRatio: "1:1"`), seguindo o molde de prompt usado nesta entrega:

```text
Edit the reference PS1 Silent Hill texture atlas at <ORIGINAL_PNG>.
Material: <descrição específica do atlas: asfalto/meio-fio/bueiros, grama musgosa, calçada de concreto, tijolo envelhecido, madeira pintada/cerca, janelas de vidro sujo e portas>.
STRICT RULES:
- Image-to-image faithful photorealistic PBR albedo restoration.
- Preserve the EXACT pixel/UV tile layout, panel edges, positions, proportions, and average desaturated dark moody brightness/palette of the input. Do NOT rearrange panels or invent text.
- Flat diffuse PBR albedo lighting (no directional sun shadows or specular glare), zero PS1 pixelation/dithering, crisp realistic real-world surface micro-grain.
- AspectRatio 1:1.
```

### 3. Derivação dos mapas PBR e QA lado a lado

Exemplo para atlas 2×2 nativo (`THR0001F.p04`):
```bash
python3 pc_port/tools/texgen/pbr_derive.py \
  --id THR0001F.p04 \
  --orig "$SCRATCH/originals/THR0001F.p04.png" \
  --quads Q00.jpg Q10.jpg Q01.jpg Q11.jpg \
  --out-root pc_port/build/gamedata/hqtex/exterior \
  --qa-dir "$SCRATCH/qa" \
  --material asphalt --width 2048 --height 2048
```

Exemplo para atlas único (`THR0003F.p04`):
```bash
python3 pc_port/tools/texgen/pbr_derive.py \
  --id THR0003F.p04 \
  --orig "$SCRATCH/originals/THR0003F.p04.png" \
  --ai thr0003f_p04.jpg \
  --out-root pc_port/build/gamedata/hqtex/exterior \
  --qa-dir "$SCRATCH/qa" \
  --material concrete --width 2048 --height 2048
```

### 4. Superfícies tileáveis seamless (`3×3`) e índice final

```bash
python3 pc_port/tools/texgen/build_tiles.py \
  pc_port/build/gamedata/hqtex/exterior "$SCRATCH"

python3 pc_port/tools/texgen/build_index.py \
  pc_port/build/gamedata/hqtex/exterior "$SCRATCH"
```

---

## Limitações conhecidas e retomada pós-cota

- **Cota do Nano Banana (`HTTP 429 ResourceExhausted`):** após 12 gerações bem-sucedidas (9 atlas 2K cobrindo **63,0%** de toda a área exterior dos 128 chunks `THR*` e **68,3%** da área do spawn `THRFF03` + vizinhos), a cota do modelo de geração de imagens se esgotou (reset indicado em ~4h50m).
- **Nenhuma textura foi simulada por filtro** para preencher os 13 atlas restantes (`THR0002F.p00/p02/p03`, `THR0003F.p13/p09`, `THR0004F.p06/p02`, `THRB401F.p00`, `THR2001F.p00`, `THR8101F.p00`, `THR5901F.p00`, `THR5801F.p12`, `PTCAR.p00`). Todos estão listados em `pending_after_quota_reset` no `index.json` prontos para retomada assim que a cota zerar.
- **Mapas PBR derivados:** `normal`, `roughness` e `ao` são derivados matematicamente do albedo restaurado por IA (não fotografados por fotogrametria), com força e faixas ajustadas por classe de material.
- **Formato de override do motor:** os arquivos em `hqtex/exterior/` estão no formato padronizado `{albedo,normal,roughness,ao}.png` para consumo do `mapgen` (GLB) ou conversão trivial para `hires_override.c` (`<stem>.png`, `<stem>_n.png`, `<stem>_orm.png` / `<stem>_r.png`).

## Interiores

Dono: agente de texturas de interior. Arquivos: `interior_compose.py`, `interior_prompts.md`, esta seção. Dados (páginas do disco, folhas da IA, resultado) ficam só em `pc_port/build/gamedata/hqtex/` (ignorado pelo git, `.gitignore:3`).

### Como o loader acha uma textura de mapa (lido no código, 2026-12-13)

- **Caminho e nome (a).** Texturas de cenário de interior são TIMs de `BG/` (ex.: `BG/SC2FT1.TIM`) carregadas pelas células do mapa. Com `resident_textures = 1` (padrão, `pc_port/src/pc_config.c:55`) cada TIM vira um *slot virtual* do pool (`src/main/fsqueue_3.c:1252-1253`). Ao registrar o slot, o loader procura a pasta com o nome do TIM sem extensão ao lado dele em `gamedata/load` (`fsqueue_3.c:1411-1431`, caminho montado por `Loose_BasePathForFile`, `fsqueue_3.c:545-566`): `gamedata/load/BG/SC2FT1/`. Dentro dela cada arquivo `<x0>_<y0>_<x1>_<y1>.png` ou `<x0>_<y0>_<x1>_<y1>.pNN.png` é uma *piece replacement* (`pc_port/src/hires_override.c:3105-3111`, parse em `3135-3160`): x1/y1 **inclusivos** em texels da página (largura nativa = x1−x0+1, `hires_override.c:3386-3387`), coordenadas < 1024, `.pNN` = linha de paleta (CLUT) 00–15 (`HIRES_POOL_MAX_ROWS`, `pc_port/include/hires_override.h:149`). Sem `.pNN` a peça vale para toda linha que não tem arquivo próprio. A pasta só é lida com `allow_loose_files = 1` (`hires_override.c:3232`; ligado em `pc_port/build/config.cfg:363`).
- **Cobertura (b).** A peça cobre **só o retângulo**: o renderizador troca a textura de um polígono pela peça quando a caixa UV do polígono cabe inteira no retângulo (`hires_override.c:3326-3328`; uso em `pc_port/PsyCross/src/gpu/PsyX_GPU.cpp:1058-1071` e no ray tracer `pc_port/src/pc_rt.c:580-615`). O resto da página continua a arte do disco. Entre peças que contêm o polígono vence a menor; arquivo do jogador vence o embutido (`hires_override.c:3369-3380`). Por isso **não é preciso compor a página inteira**. As alternativas de página inteira existem, mas são piores aqui: `BG/<TIM>.TIM.pNN.png` por linha de paleta exige `.p00` presente (`fsqueue_3.c:408-421`) e substitui a página toda daquela linha (`fsqueue_3.c:1489-1540`); `BG/<TIM>.png` substitui todas as linhas com uma imagem só (`fsqueue_3.c:1449-1475`).
- **Resolução (c).** Qualquer tamanho; não há teto no código além de `GL_MAX_TEXTURE_SIZE`, arquivo < 64 MiB (`hires_override.c:2846`), 192 peças por TIM (`PIECE_MAX`, `3115`) e 48 TIMs com peças carregados ao mesmo tempo (`PIECE_SET_MAX`, `3114`). Peça no tamanho nativo exato é amostrada em NEAREST; maior, em LINEAR + mipmaps (`hires_override.c:3356`). Carrega na primeira vez que um polígono dela é desenhado (`3336-3367`).
- **Companheiros PBR (d).** Para `X.png`: `X_n.png` normal tangente, convenção OpenGL (verde = +Y), e `X_orm.png` R = oclusão, G = rugosidade, B = metal (`hires_override.c:2795-2802`, leitura em `2947-2969`). Alternativas: `X_r.png`/`X_m.png` em cinza no lugar do ORM (`2970-3013`) e `X_h.png` altura no alfa do normal (`3014-3057`). O stem é o caminho sem a última extensão, então `224_96_255_125.p01.png` → `224_96_255_125.p01_n.png`; esses nomes não são lidos como peças (`3155-3157`). O shader recebe os mapas pela textura (`PsyX_GPU.cpp:1073-1088`). PNG lido por `stb_image` como RGBA8; alfa 0 = texel transparente.

### Fluxo

1. Inventário (já feito pelo agente anterior, `_interior_work/survey.py`/`extra.py`): `rows.json` + `extra.json` = por página `<TIM>.pNN` a área desenhada, células e retângulos UV dos polígonos (`[x0,y0,x1,y1,área]`, x1/y1 exclusivos), `orig/<TIM>.pNN.png` = página 256×256 decodificada naquela paleta.
2. Folha 4×4: `python3.14 -I pc_port/tools/texgen/interior_compose.py --make-sheet <nome>` escreve `<nome>.png` (1024², células 256² esticadas a partir do maior retângulo de cada página) e `<nome>.json` (página → retângulo, na ordem das células) para as 16 páginas de maior área ainda sem peça; `--pages K1 … K16` escolhe à mão.
3. IA: prompt em `interior_prompts.md`; salvar a saída em `_interior_work/`.
4. Compor: `python3.14 -I pc_port/tools/texgen/interior_compose.py --sheet <nome>:<nome>.json:<nome>.png:<saída-ia>.png` (as três folhas já feitas estão embutidas em `SHEETS`).
   - Valida cada célula: assinatura RGB 12×12 de cada célula da saída contra todas as da entrada; aceita só se a melhor correspondência for a própria célula e a correlação ≥ 0,6 (`--reject` descarta à mão).
   - Recorta a célula, redimensiona (Lanczos) para retângulo × 8, e faz transferência de baixa frequência: ganho por canal = blur(original ampliado)/blur(IA), σ = 2,5 texels originais. Sombreado, gradientes e cor média vêm do disco (a iluminação do jogo foi calibrada neles); o detalhe fino vem da IA. Depois confere luminância e saturação médias (±10%; páginas cinza ficam cinza).
   - Alfa = alfa do TIM no retângulo, ampliado em NEAREST (texels transparentes idênticos ao original).
   - `_n` e `_orm` derivados da luminância da própria peça (altura = luminância suavizada; AO = cavidade; rugosidade 0,6–1,0; metal 0). `--no-pbr` desliga.
   - Saída em `pc_port/build/gamedata/hqtex/interior/`: `BG/<TIM>/<x0>_<y0>_<x1>_<y1>.pNN{,_n,_orm}.png`, `preview/<página>.png` (página original | página com a peça | zoom original | zoom novo) e `index.json`.
5. Instalar/remover: `--install` copia `BG/` para `gamedata/load/BG/` (faz backup em `gamedata/load/.interior_backup/` do que sobrescrever, manifesto em `hqtex/interior/installed.json`); `--uninstall` remove exatamente o que instalou. Para reinstalar depois de compor de novo: `--uninstall` e então `--install`.

Interpretador: `python3.14` (o script acrescenta `~/.local/lib/python3.14/site-packages`, onde estão Pillow 12.3 e numpy 2.5; o `python3` 3.15 padrão não tem numpy compatível).

### REPORT (2026-12-13)

- 48 células das 3 folhas da IA; **47 aceitas, 1 descartada**: `DRG04.p00` (folha `more`, célula 1, correlação 0,25 e a saída casou melhor com a célula 7: conteúdo/ordem não confirmados).
- Mapeamento das folhas confirmado por correlação: `base.png`→`base-ai.png` (= `exec-9affbc0c…`), `second.png`→`exec-710ffcf0…`, `more.png`→`exec-4161526a…` (todas as outras células com a própria como melhor correspondência, correlação 0,73–0,98). `style.png` não corresponde a nenhuma saída.
- 47 peças × (cor + `_n` + `_orm`) = 141 PNGs, ×8 por texel (128–768 px por lado), em 26 TIMs. Cobrem 9,0% da área de polígonos de interior inventariada (2.505 páginas).
- Luminância média final dentro de ±6% do original em todas; saturação dentro de ±10%, exceto `SU1FT1.p00` (−10,8%, página quase preta; diferença absoluta < 1/255).
- Revisão visual: todas as 47 lado a lado (original × nova) e as 3 folhas célula a célula. Nenhuma mudou de layout; `HP1F011.p01` (moldura no topo) e `THR02HMF.p03` (grade de azulejos 6×6 igual à original) conferidos em zoom. As cercas `SU1FT1.p00` e `SU2FC11.p00` mantêm o recorte transparente exato do TIM, por isso o ganho nelas é pequeno.
- No jogo (sem recompilar, `./SilentHillPC -skiptogame`, 2026-12-13 09:09): o log `SilentHill_20261213_090925.log` mostra `[PIECES] gamedata/load/BG/HU1F131: 1 piece replacement(s)`, ou seja, o loader achou e aceitou a pasta, sem `[PBR] … unreadable` nem avisos. A cena inicial (ônibus, mapa `map0_s02`, tag `ER`) não desenha nenhum dos 47 retângulos, então a linha `[PIECES] loaded …` (desenho) e o visual nos interiores **não foram validados**; não há argumento de linha de comando para ir a uma sala.

| página | célula | texels → px | corr | Δ lum | Δ sat |
|---|---|---|---|---|---|
| SU1FT1.p01 | base#0 | 49x64 → 392x512 | 0.96 | +1.9% | -0.7% |
| SU2FB12.p00 | base#1 | 63x64 → 504x512 | 0.93 | +2.2% | -1.7% |
| SUBFB2.p00 | base#2 | 64x64 → 512x512 | 0.88 | +1.8% | -2.2% |
| SU1FTD1.p00 | base#3 | 64x64 → 512x512 | 0.92 | +2.5% | -1.9% |
| DRG04.p01 | base#4 | 64x64 → 512x512 | 0.89 | +2.4% | -0.0% |
| DRG02.p04 | base#5 | 64x64 → 512x512 | 0.77 | +1.4% | -0.0% |
| DRUG01.p02 | base#6 | 63x93 → 504x744 | 0.81 | +3.5% | -6.5% |
| HU2F101.p00 | base#7 | 33x33 → 264x264 | 0.94 | +3.1% | -0.5% |
| HP1F131.p00 | base#8 | 33x32 → 264x256 | 0.96 | +0.2% | -0.1% |
| HP1F011.p02 | base#9 | 32x32 → 256x256 | 0.93 | +0.5% | +0.6% |
| HP1F011.p01 | base#10 | 33x16 → 264x128 | 0.97 | +0.6% | +0.7% |
| HP1F092.p01 | base#11 | 33x39 → 264x312 | 0.95 | +0.2% | +3.2% |
| SPUM602F.p00 | base#12 | 32x32 → 256x256 | 0.94 | +0.4% | +0.1% |
| THR02HMF.p00 | base#13 | 32x32 → 256x256 | 0.92 | +0.6% | -1.4% |
| THR02HMF.p01 | base#14 | 47x48 → 376x384 | 0.89 | +1.9% | -0.8% |
| THR02HMF.p02 | base#15 | 49x48 → 392x384 | 0.94 | +1.4% | -0.4% |
| SC2FT1.p01 | second#0 | 32x30 → 256x240 | 0.95 | +0.6% | -0.0% |
| SC2FT1.p02 | second#1 | 32x32 → 256x256 | 0.92 | -0.9% | +0.6% |
| SC2FT1.p08 | second#2 | 32x33 → 256x264 | 0.93 | -0.7% | +5.2% |
| SC1FTD2.p00 | second#3 | 32x32 → 256x256 | 0.96 | +0.4% | -0.0% |
| HU2F031.p00 | second#4 | 33x32 → 264x256 | 0.92 | +1.6% | -1.7% |
| HU2F031.p02 | second#5 | 33x32 → 264x256 | 0.97 | +2.4% | -2.0% |
| HU1F131.p00 | second#6 | 33x32 → 264x256 | 0.93 | +0.1% | -0.4% |
| ER_SQSU1.p00 | second#7 | 64x64 → 512x512 | 0.94 | +3.2% | -0.8% |
| ER_AQSH1.p05 | second#8 | 49x49 → 392x392 | 0.83 | +0.3% | -2.8% |
| ER_AQRM1.p00 | second#9 | 52x55 → 416x440 | 0.86 | -0.5% | -3.9% |
| ER_INDI1.p01 | second#10 | 33x39 → 264x312 | 0.95 | +0.7% | +0.8% |
| ER_INDI1.p00 | second#11 | 33x32 → 264x256 | 0.95 | +0.7% | -0.1% |
| SPUM601F.p01 | second#12 | 64x64 → 512x512 | 0.92 | -0.2% | +4.1% |
| THR02HMF.p03 | second#13 | 48x48 → 384x384 | 0.96 | +1.0% | +2.7% |
| THR02HMF.p08 | second#14 | 48x48 → 384x384 | 0.97 | +1.0% | +0.1% |
| THRCF4.p04 | second#15 | 64x33 → 512x264 | 0.93 | +0.5% | +0.2% |
| DRG02.p00 | more#0 | 33x24 → 264x192 | 0.91 | +0.2% | +0.9% |
| DRG01.p07 | more#2 | 81x63 → 648x504 | 0.83 | +1.1% | -8.8% |
| ER_AQSH1.p00 | more#3 | 17x71 → 136x568 | 0.89 | +1.2% | -0.4% |
| HP1F011.p00 | more#4 | 32x32 → 256x256 | 0.93 | +0.8% | +1.0% |
| HP1F092.p00 | more#5 | 32x56 → 256x448 | 0.90 | +1.1% | +0.0% |
| SC2FT1.p00 | more#6 | 33x33 → 264x264 | 0.93 | +0.1% | +2.7% |
| SPUM601F.p00 | more#7 | 64x96 → 512x768 | 0.91 | +0.8% | +1.5% |
| SU1FT1.p00 | more#8 | 64x64 → 512x512 | 0.73 | +1.6% | -10.8% |
| SU2FC12.p00 | more#9 | 32x32 → 256x256 | 0.90 | +6.0% | -2.6% |
| SC1FSE1.p00 | more#10 | 32x48 → 256x384 | 0.87 | -0.7% | +4.0% |
| HUB2021.p00 | more#11 | 64x64 → 512x512 | 0.91 | +0.7% | -1.6% |
| THR83HMF.p00 | more#12 | 32x33 → 256x264 | 0.90 | +0.1% | +0.4% |
| SC2FT2.p00 | more#13 | 33x32 → 264x256 | 0.98 | -0.1% | +0.0% |
| HP1F011.p03 | more#14 | 33x32 → 264x256 | 0.95 | +0.7% | -3.5% |
| SU2FC11.p00 | more#15 | 64x64 → 512x512 | 0.76 | +0.7% | -9.7% |


## Exteriores — instalação

Dono: agente de texturas (instalação das peças exteriores). Arquivo: `exterior_install.py`. Dados (survey do disco, peças, previews) ficam só em `pc_port/build/gamedata/hqtex/_exterior_work/` e `.../hqtex/exterior_pieces/` (ignorados pelo git). Nada de `hqtex/exterior` nem de `hqtex/interior` é alterado.

### O que faz

`python3.14 -I pc_port/tools/texgen/exterior_install.py` (sem flags) monta as peças; `--dry-run` só relata (nada é escrito, vale também com `--install`/`--uninstall`); `--install` copia `exterior_pieces/BG/` para `gamedata/load/BG/` (backup em `gamedata/load/.exterior_backup/` do que sobrescrever; manifesto em `hqtex/exterior_pieces/installed.json`; recusa se algum nome já for peça de interior); `--uninstall` remove exatamente o que instalou e devolve os backups. Mesmo esquema de peças do loader que as de interior (seção **Interiores**, `hires_override.c:3105-3395`).

1. **Regiões reais de uso.** Percorre os 128 chunks `THR*` do disco (`ipd2gltf`: `parse_ipd`/`parse_lm`, mesmas contagens de instância que `inventory.py`) e guarda, por página `<TIM>.pNN`, a caixa UV de cada polígono com a área mundial desenhada. Caixas que se sobrepõem formam uma região; a região é o retângulo envolvente (x1/y1 inclusivos, como o loader compara: `HiresOverride_PieceLookup`, `hires_override.c:3304-3320`, aceita a borda final como último texel ou o seguinte).
2. **Correlação estrutural.** Pearson da luminância, página do disco × atlas IA, com média por blocos de 4×4 texels (64×64 numa página inteira) só nos texels opacos. `< 0,60` descarta a região; se a região era a união de várias caixas, cada caixa recebe veredito próprio. Regiões com lado `< 8` texels (tiras, polígonos de cor sólida: 0,2–1,2 m² cada) não se restauram e ficam com a arte do disco. Uma região contida em outra aceita é removida (sairia do mesmo atlas).
3. **Cor.** Recorte 8× do `albedo.png` e `interior_compose.compose` (importado, não duplicado): ganho de baixa frequência a partir da página do disco (σ = 2,5 texels originais), luminância e saturação médias dentro de ±10% da original, alfa = alfa do TIM no retângulo (nenhum dos 9 atlas tem recorte; o código preserva se houver).
4. **PBR.** Não deriva de novo: corta `normal.png` (OpenGL, verde +Y) → `<peça>_n.png`, e `ao.png` + `roughness.png` → `<peça>_orm.png` (R = AO, G = rugosidade, B = 0, alfa 255).
5. **Nomes.** `loader_ok()` aplica o teste de `piece_parse` (`hires_override.c:3135-3166`: `%d_%d_%d_%d` + `.pNN.png`, x1≥x0, y1≥y0, x1,y1 < 1024, linha < 16) e aceita `_n`/`_orm` como companheiros (stem sem a última extensão, `2795-2802`). Pasta = `BG/<TIM>/` ao lado de `BG/<TIM>.TIM` (`fsqueue_3.c:1411-1431`).

Os 5 `tile_*` (`tile_asphalt`, `tile_sidewalk_concrete`, `tile_grass_moss`, `tile_brick_grey`, `tile_wood_fence`) são materiais seamless para o agente de mapa (mapgen/GLB). Não são páginas do disco, não têm retângulo UV e **não são instalados como peças**.

### Cobertura (2026-12-13)

- **17 peças × (cor + `_n` + `_orm`) = 51 PNGs** em `BG/THR0001F` (6 paletas: p00–p05), `BG/THR0002F` (p01, p04) e `BG/THR0003F` (p04). Resolução 8× por texel: de 216×256 a 1288×776 px (a maior em área: `THR0001F.p00` 0_0_159_127, 1280×1024).
- Cobrem **63,0%** da área mundial desenhada dos 128 chunks `THR*` (91.504,6 de 145.194,7 m²); o resto dos 9 atlas (2,8 m² em tiras < 8 texels) fica no disco. Nenhuma região foi descartada por correlação (mín. 0,91, típico 0,97–1,00): o atlas IA preserva o layout da página.
- Memória: 105,6 MiB se as 17 peças estiverem residentes ao mesmo tempo com os 3 mapas (RGBA8 + mipmaps, `w·h·4·4/3`), muito abaixo de 1 GB. Cada peça só sobe à GPU quando um polígono dela é desenhado.

| página | região | texels → px | corr | Δ lum | Δ sat |
|---|---|---|---|---|---|
| THR0001F.p04 | 128_0_223_127 | 96x128 → 768x1024 | 0.999 | -0.7% | -0.6% |
| THR0001F.p04 | 224_0_255_95 | 32x96 → 256x768 | 1.0 | -0.3% | +4.5% |
| THR0001F.p04 | 228_96_254_127 | 27x32 → 216x256 | 0.999 | -0.6% | +6.9% |
| THR0001F.p01 | 0_127_160_223 | 161x97 → 1288x776 | 0.97 | -0.7% | -5.7% |
| THR0001F.p02 | 0_191_128_255 | 129x65 → 1032x520 | 0.992 | -0.3% | +1.6% |
| THR0001F.p02 | 128_191_224_255 | 97x65 → 776x520 | 0.976 | -0.1% | -2.9% |
| THR0001F.p00 | 0_0_159_127 | 160x128 → 1280x1024 | 0.989 | -0.3% | -0.0% |
| THR0001F.p00 | 128_128_159_159 | 32x32 → 256x256 | 0.997 | -0.3% | -5.5% |
| THR0001F.p03 | 224_191_255_255 | 32x65 → 256x520 | 0.984 | -0.3% | -0.4% |
| THR0001F.p05 | 160_127_255_191 | 96x65 → 768x520 | 0.993 | +0.1% | -0.4% |
| THR0002F.p04 | 0_5_95_159 | 96x155 → 768x1240 | 0.99 | +0.0% | -0.7% |
| THR0002F.p04 | 96_160_127_191 | 32x32 → 256x256 | 0.996 | -0.2% | +1.2% |
| THR0002F.p04 | 64_160_95_191 | 32x32 → 256x256 | 0.989 | +0.4% | +1.1% |
| THR0002F.p01 | 0_0_127_63 | 128x64 → 1024x512 | 0.994 | -1.2% | +3.4% |
| THR0002F.p01 | 192_199_200_239 | 9x41 → 72x328 | 0.912 | +0.0% | +0.0% |
| THR0002F.p01 | 128_223_191_255 | 64x33 → 512x264 | 0.947 | -0.2% | -7.3% |
| THR0003F.p04 | 64_191_128_255 | 65x65 → 520x520 | 0.992 | -1.2% | +2.9% |

### O que falta

- **13 atlas pendentes** até a cota do gerador de imagens renovar (~5 h; lista em `pending_after_quota_reset` no `hqtex/exterior/index.json`): `THR0002F.p00/p02/p03`, `THR0003F.p13/p09`, `THR0004F.p06/p02`, `THRB401F.p00`, `THR2001F.p00`, `THR8101F.p00`, `THR5901F.p00`, `THR5801F.p12`, `PTCAR.p00`. Quando existirem em `hqtex/exterior/<id>/`, rode `--uninstall`, o script sem flags e `--install` (ele já lê todos os `ps1_atlas` do `index.json`; o `index.json` precisa ter `original.orig_size` e `new_size`).
- Polígonos de 1 texel em (0,255) (`THR0001F.p04` 0,4 m², `.p00` 0,9 m²) e duas tiras de `THR0003F.p04` (1,4 m²) ficam com a arte do disco.
- A região `THR0002F.p01` 0_0_127_63 recebeu do modelo barras de ferro sobre o que era madeira vertical: layout e luminância conferem (corr 0,99), mas a leitura mudou. Se incomodar, apague os 3 arquivos dessa peça e reinstale.

### Convivência com o agente de mapa

Chunk substituído por `BG/<IPD>.glb` (`world_mesh = 1`, `pc_world_mesh.c`) usa as texturas embutidas no GLB e **não passa** por estas peças. Hoje `load/BG` tem GLB para os 128 `THR*`, mas `world_mesh = 0` (padrão): com ele desligado os chunks vêm do disco e as peças valem. Com `world_mesh = 1` elas só atingem o que não vem de GLB (modelos globais, sprites, o que o GLB não cobrir). Para o GLB, o `mapgen` deve consumir `hqtex/exterior/<TIM>.pNN/*.png` direto (UVs originais da página).

## Upscale local por rede (sem cota de IA)

Dono: agente TEXTURAS. Arquivos: `upscale.py` (upscale), `glb_retex.py` (troca de imagens em GLB), `coverage.py` (medidor). Dados ficam em `pc_port/build/texup/` (venv, modelos, cache) e `pc_port/build/gamedata/hqtex/upscaled/` (ignorados pelo git).

### Ambiente

```bash
cd pc_port/build/texup
uv venv -p 3.13 venv && VIRTUAL_ENV=$PWD/venv uv pip install torch spandrel pillow numpy
# modelos em models_dl/ (diretório só deles); upscale.py confere o SHA-256 antes de carregar,
# e carrega com torch.load(weights_only=True) (sem executar pickle)
```

| apelido | arquivo | licença | resultado nas amostras |
|---|---|---|---|
| `ultrasharp` (padrão) | `4x-UltraSharp.pth` | CC BY-NC-SA 4.0 (uso pessoal ok) | único que mantém grão e arranhões na jaqueta; letreiro igual aos outros |
| `x4plus` | `RealESRGAN_x4plus.pth` | BSD-3 | alisa a jaqueta (plástico) |
| `anime6b` | `RealESRGAN_x4plus_anime_6B.pth` | BSD-3 | idem, mais chapado |
| `general` | `realesr-general-x4v3.pth` | BSD-3 | rápido, borra detalhe |
| `swinir` | `003_realSR_BSRGAN_DFO_s64w8_SwinIR-M_x4_GAN.pth` | Apache-2.0 | liso, 4× mais lento |

Escolha feita pelos recortes reais (letreiro `THR1201F.p08` e `HarryCoat` do `CHARA/HERO.glb`), não pela teoria. MPS no M4: ~2 s por página 256² inteira; com regiões de uso, ~1 página/s.

### O que `upscale.py` faz com uma página RGBA

1. RGB dos texels transparentes preenchido pelo vizinho opaco (sem franja escura).
2. De-dither bilateral 3×3 na resolução nativa (`--no-dedither` para texturas que não são PS1, ex.: mods de personagem).
3. Rede 4× **por região de uso** (retângulos UV reais, unidos quando se sobrepõem), com borda replicada de 8 texels, para não sangrar tiles vizinhos. Fora das regiões: bicúbico (não é amostrado).
4. Alfa reconstruído à parte: máscara do TIM → bicúbico 4× → blur σ = 0,7 texel → smoothstep em 0,38–0,62. O alpha-test (0,5) passa a ter contorno liso em vez de degraus.
5. Cache em `build/texup/cache/<sha256(png + versão + modelo + regiões)>.png`; rodar de novo não recalcula.

```bash
P=pc_port/build/texup/venv/bin/python
$P -I pc_port/tools/texgen/upscale.py in.png out.png [--model ultrasharp] [--regions r.json] [--no-dedither]
$P -I pc_port/tools/texgen/upscale.py --batch in_dir out_dir          # regiões opcionais em JSON {arquivo: [[x0,y0,x1,y1],...]}
$P -I pc_port/tools/texgen/upscale.py --pbr out.png                   # out_n.png (OpenGL, verde +Y) e out_orm.png
# todas as páginas de um survey, lidas do disco -> hqtex/upscaled/<TIM>.pNN/albedo.png
$P -I pc_port/tools/texgen/upscale.py --pages pc_port/build/gamedata/hqtex/_exterior_work/survey.json \
      pc_port/build/gamedata/hqtex/upscaled [--only THR1201F ...]
```

Uso como biblioteca (agente HUD): `import upscale as U; U.cached_upscale(src_png, dst_png, model, regions, dedither)`.

### Como chega ao jogo

- **Mundo (`world_mesh = 1`, o padrão do usuário):** o motor usa só as texturas embutidas em `load/BG/<IPD>.glb`. `mapgen/build_map.py` lê `hqtex/upscaled/` como terceira raiz (`exterior` > `interior` > `upscaled`): onde há atlas IA ele vence; nas outras páginas entra o upscale no lugar do Lanczos. Normal/ORM continuam derivados pelo mapgen (normal da luminância do albedo novo, ORM do classificador + CC0). Tamanho no GLB igual ao de antes (1024² por página 256²), então a VRAM do mundo não muda.
- **Personagens:** `glb_retex.py upscale IN.glb OUT.glb --no-dedither` sobe cada imagem PNG embutida (máx. 2048), sem mexer em malha/UV/material.
- **Pieces (`world_mesh = 0` e o que o motor ainda desenha pelo caminho stock):** `upscale.py --install-pieces gamedata/hqtex/upscaled <load/BG> [--only TIM ...] --manifest <json>` copia cada página como peça de página inteira `BG/<TIM>/0_0_<w-1>_<h-1>.pNN.png`. Não sobrescreve arquivo que não esteja no manifesto. Testado no sandbox com `THR1201F`/`THR1202H`: as peças carregam (`[PIECES] loaded …`), mas os toldos vistos de baixo e as copas do `map2_s00` não mudaram, então **não estão instaladas** para o usuário.

### Cobertura

`python3 -I pc_port/tools/texgen/coverage.py` grava `pc_port/tools/texgen/coverage.json`: por chunk (IPD) e por tag de mapa, % da área mundial de polígonos por fonte (`ai`, `piece`, `upscaled`, `original`). Chunk sem GLB conta como original. Página upscaled só conta quando o GLB instalado é mais novo que o albedo, porque um GLB mais velho ainda embute a versão antiga. `--survey-out <arquivo>` grava também as regiões UV de todas as 4.927 páginas de todos os mapas (entrada de `upscale.py --pages` para interiores).

### Estado instalado (2026-12-13)

- Os 128 `load/BG/THR*.glb` foram reconstruídos com `hqtex/upscaled` (`run_batch.py --tag THR --out build/texup/glb_stage`) e instalados. Os anteriores estão em `load/.texturas_backup/BG/`. Para voltar: `mv load/.texturas_backup/BG/THR*.glb load/BG/`.
- `load/CHARA/HERO.glb` passou por `glb_retex.py upscale --no-dedither` (4 imagens de 256/512 para 1024/2048, +64 MB de VRAM). O original está em `load/.texturas_backup/CHARA/HERO.glb`. `SIBYL` já tem base 2048 e ficou como está. `LISA` (base 1024) também ficou: o ganho é pequeno para o custo de VRAM.
- O atlas IA `THR0002F.p01` foi rejeitado (a madeira virou grade de ferro) e está em `hqtex/exterior/_rejected_THR0002F.p01`. As 3 peças dele estão em `load/.texturas_backup/BG/THR0002F/`, fora do `installed.json`. A página agora usa o upscale.
- Os 345 GLBs não-THR também foram reconstruídos (`run_batch.py --tag <TAG> --out build/texup/glb_stage_int`, com as mesmas 17 rejeições "no triangle geometry" do build original) e instalados, com backup no mesmo lugar. Para voltar tudo: `mv load/.texturas_backup/BG/*.glb load/BG/`.
- Cobertura: 98,9% da área de polígonos com textura nova (THR: IA 61,7% + upscale 38,2%; interiores quase só upscale).
- Prints: `build/gamedata/qa/texturas/`.

### Rodada 2 (2026-12-13): TIM de VRAM fixa e letreiro

- **TIM carregado em VRAM fixa (ex.: `BG_ETC.TIM`, sprite das copas):** o motor aceita um override por linha de CLUT em `load/TIM/<NOME>.TIM.pNN.png` (`fsqueue_3.c` PostLoadTim; o log mostra `N loose CLUT-row override(s)`). Gere com:
  `build/texup/venv/bin/python -I tools/texgen/upscale.py --tim-rows <disco>/TIM/BG_ETC.TIM <saida>`
  e copie os `BG_ETC.TIM.pNN.png` para `build/gamedata/load/TIM/`.
- **Letreiro "CAFE 5to2":** `build/texup/venv/bin/python -I tools/texgen/sign_cafe.py` grava as peças em `hqtex/signs/`. Depois reconstrua o chunk: `Blender -b -P tools/mapgen/build_map.py -- THR0001 --out <stage>` e copie `THR0001.glb` para `load/BG/`.
- **Serrilhado em GLB do mundo com textura lisa:** antes de mexer na textura, confira se o binário tem `glVertexAttrib1f(a_geom3d, 1.0f)` em `GR_DrawModernMesh`. Sem isso, toda malha moderna é amostrada em nearest.

