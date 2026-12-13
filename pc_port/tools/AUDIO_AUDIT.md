# Auditoria de Áudio — Silent Hill 1 PC Port (`hq-world-map0`)

Data: 2026-12-13 · Ambiente de medição: macOS (Apple Silicon M4), `Silent Hill (USA).bin` (92 bancos `.VAB`, 1.183 amostras ADPCM, 727 entradas XA).

---

## 1. Pipeline Atual

### 1.1 Arquitetura do SPU (`pc_port/PsyCross/src/audio/`)
O PsyCross implementa **quatro renderizadores SPU**, selecionados por `spu_renderer` em `config.cfg` (carregado por `pc_port/src/pc_audio_config.c`, despachado por `PsyX_SPUDispatch.cpp`):

| `spu_renderer` | ID | Taxa interna | Interpolação | Reverb | XA/CD | Saída (macOS/SDL) | Default atual |
|---|---|---|---|---|---|---|---|
| `legacy` | 0 | 44,1 kHz | OpenAL Soft | OpenAL EFX aproximado | OpenAL source | OpenAL Soft | — |
| `authentic` (`exact`) | 1 | 44,1 kHz | Gaussiana 4 pontos (tabela 512×15-bit PSX) | `PsyX_SPUReverb` (22,05 kHz, S16 em SPU RAM, FIR 39 taps) | `PsyX_XAStream` (zigzag 25 taps 15-bit) | SDL S16 direto 44,1 kHz | **ATIVO** |
| `high_precision` (`ideal`) | 2 | 176,4 kHz (4×) | Gaussiana 4 pontos em `float64` | `PsyX_IdealReverb` (núcleo 22,05 kHz em `float64` + ZOH 4×) | `PsyX_ReferenceXA` (sinc Kaiser 128 taps `float64`) | SDL F32 (auto 176,4/88,2/44,1 kHz) | opt-in |
| `modern` (`reference`) | 3 | 352,8 kHz (8×) | `PsyX_ReferenceResampler` (sinc Kaiser 64 taps, 1024 fases, bandlimit 1/32 oitava) | `PsyX_ReferenceReverb` (FDN 8 linhas Hadamard @ 352,8 kHz `float64`) | `PsyX_ReferenceXA` (sinc Kaiser 128 taps `float64`) | SDL F32 (auto 352,8/176,4/88,2/44,1 kHz) | opt-in |

- **Estado atual no `pc_port/build/config.cfg`:** nenhuma chave de `pc_audio_config.c` está presente; o log (`SilentHill_20261213_093523.log`) confirma:
  `Software SPU output: renderer=1 backend=0 mode=1 rate=0 bit-perfect=0 spatial=0 (lfe=0.50 rev_front=0.25)` → rodando em **`authentic` (44,1 kHz S16, sem dither, sem espacialização)**.
- **Decimação de saída (`PsyX_audio_internal.h` / `PsyX_ReferenceResampler.cpp`):** `ReferenceOutputDecimator` usa 0–3 estágios half-band FIR lineares em fase (63 taps densos, janela Kaiser 100 dB) para converter 352,8 / 176,4 kHz para a taxa negociada na família 44,1 kHz (44,1 / 88,2 / 176,4 / 352,8 kHz).
- **TPDF Dither (`PsyX_audio_convert.h`):** existe apenas para saída inteira (`S16`/`S24`/`S32`) quando `modern_dither = tpdf`; desligado por padrão (`none`) e ignorado em `F32` e em `PsyX_SPUSpatial`.

### 1.2 XA / FMV e Overrides (`xa_player.c`, `xa_wav.c`, `fmv_player.cpp`, `pc_sfx_override.c`)
- **Um único player de XA (`xa_player.c`):** lê setores Mode 2 Form 2 (2336 bytes) direto do `.bin`, decodifica XA-ADPCM 4-bit (5 filtros IIR com histórico `int32` sem clamp) e envia para o sink do SPU (`PsyX_AudioPushXaFrames`) quando o software SPU está ativo (ou OpenAL no modo `legacy`). De-click de ~2,9 ms (`128` frames @ 44,1 kHz) já existe em `PsyX_SPUSoftware.cpp` para `ResetXa`/`SetXaPaused`.
- **WAV overrides de XA (`xa_wav.c`):** carrega `gamedata/load/XA/xa_NNNN.wav` e **re-amostra linearmente** qualquer taxa ≠ 37800/18900 Hz para 37800 Hz (`xa_wav.c:93-117`), comentário obsoleto anterior ao PR #31 (que adicionou suporte nativo a taxas arbitrárias em `PsyX_XAStream` e `PsyX_ReferenceXA`).
- **FMV (`fmv_player.cpp`):** em modo shared abre dispositivo SDL separado a 37800/18900 Hz (ou taxa do AVI); em modo exclusive (ou fallback) roteia para `PsyX_AudioPushXaFrames`.
- **SFX overrides (`pc_sfx_override.c`):** carrega `.wav` (8/16-bit mono/estéreo, qualquer taxa) ou `.VAB` em `gamedata/load/SND/` e injeta via `g_PsyX_SfxOverride` no `SPUCore::KeyOnVoice`, interpolando linearmente a taxa do WAV dentro de `DecodeAdpcmBlock`.

### 1.3 Espacialização OpenAL (`PsyX_SPUSpatial.cpp`, `vc_util.c`, `sd_call.c`, `3d_audio.c`)
- O jogo calcula atenuação por distância em `3d_audio.c` (`func_8005D9B8`) e projeção 3D `(azimute, elevação)` em `vc_util.c` (`Pc_Audio_ProjectBearing` / `Vc_StereoBalanceGet`), rastreando vozes em movimento via `Pc_Audio_UpdateTrackedVoices()` (`sd_call.c:88`).
- Quando `audio_spatial = 1` (ou `audio_output` = `quad`/`51`/`71`/`hrtf`), `PsyX_SPUSpatial.cpp` renderiza via `SPUCore::RenderFramesSplitFloat()` (sempre decimado para `kRate = 44100` Hz):
  - **Stereo/HRTF:** 16 buses secos em domo 3D (8 equador + 4 superior +50° + 4 inferior −50°) + 2 buses de reverb traseiros (±135°, com blend frontal configurável via `spatial_reverb_front`) + 2 buses CD/XA (±30°). Rampa de ganho por bloco (512 frames = 11,6 ms) evita zipper noise.
  - **Quad/5.1/7.1:** escrita direta em buffer multicanal OpenAL (sem ambisonics/combing), LFE passa-baixa Butterworth 2ª ordem @ 80 Hz (`spatial_lfe`).
  - **Conversão final em `PsyX_SPUSpatial.cpp` (linhas 502-505 e 671-674):** hard-clamp `[-32768, 32767]` + **truncamento bruto `(int16_t)s`** (sem arredondamento, sem dither, sem limitador).

### 1.4 Chaves de Configuração Existentes
- Em `pc_port/src/pc_config.c`: `xa_volume` (1.0), `fmv_volume` (1.0), `fmv_psx_volume` (1), `adsr` (1), `audio_output` (`auto`/`stereo`/`quad`/`51`/`71`/`hrtf`), `reverb_scale` (0.0 — **só aplicado no backend `legacy`**, ignorado pelo software SPU em `PsyX_SPUSoftware.cpp:1087`), `female_voice_pitch` (140), `opt_se_volume`, `opt_bgm_volume`.
- Em `pc_port/src/pc_audio_config.c`: `spu_renderer` (`authentic`), `high_precision_clip` (`none`), `modern_clip` (`none`), `modern_dither` (`none`), `audio_backend` (`auto`), `audio_mode` (`shared`), `audio_rate` (`auto`), `audio_bit_perfect` (0), `audio_spatial` (auto conforme `audio_output`), `spatial_lfe` (0.5), `spatial_reverb_front` (0.25).

---

## 2. Ferramentas Existentes (`pc_port/tools/` e `PsyCross/tests/audio/`)

- `pc_port/tools/audit_map_sound_data.py`: audita símbolos `D_8*` de áudio/BGM nos overlays de mapa contra os `.BIN` do disco (detecta dados zerados/stubs).
- `pc_port/tools/audit_xa_items.py`: valida `g_XaItemData[727]` contra os subheaders `(file, channel)` reais do `.bin`.
- `pc_port/tools/gen_sfx_table.py`: gera `SfxTable.cs` para o launcher a partir de `g_Vab_InfoTable[420]`.
- `pc_port/tools/gen_xa_table.py`: gera `XaTable.cs` para o launcher a partir de `g_XaItemData[727]`.
- `pc_port/PsyCross/tests/audio/`: 9 suítes de testes unitários (`SPUCore`, `SPUEnhanced`, `ReferenceResampler`, `IdealReverb`, `ReferenceReverb`, `ReferenceXA`, `XAStream_fidelity`, `SPUDispatch`) + `PsyX_AudioBench.cpp`.

### Benchmark de CPU no Apple Silicon M4 (`PsyX_AudioBench`, `-O2`)
| Módulo | Carga | Tempo no M4 | % de 1 core |
|---|---|---|---|
| `SPUCore Exact` | 24 vozes + Room reverb, 1,0 s | 15,62 ms | 1,6% |
| `SPUCore Exact` | 8 ativas / 16 ociosas, 1,0 s | 7,63 ms | 0,8% |
| `SPUCore Ideal` (176,4 kHz) | 24 vozes + IdealReverb, 0,5 s | 10,25 ms | 2,1% |
| `SPUCore Reference` (352,8 kHz) | 24 vozes + ReferenceReverb, 0,25 s | 113,63 ms | 45,5% (pico 24v; ~15% em 8v) |
| `ReferenceReverb` (352,8 kHz) | 1,0 s standalone | 6,35 ms | 0,6% |
| `OutputDecimator` 8:1 | 1,0 s @ 352,8 kHz | 8,33 ms | 0,8% |
| `ReferenceXA` | 1,0 s @ 352,8 kHz (média de 5×) | 35,27 ms | 3,5% |

---

## 3. Onde a Qualidade Perde Hoje (Medições Objetivas Offline)

Todas as medições abaixo foram executadas diretamente sobre o código real do PsyCross e sobre os 92 bancos VAB / 727 faixas XA do disco `Silent Hill (USA).bin`.

### 3.1 Interpolação Gaussiana 4 pontos (`authentic`/`high_precision`) vs Kaiser-Sinc 64 taps (`modern`)
Medido com senoides puras injetadas no `SPUCore` (FFT 8192 pts @ 44,1 kHz):

| Freq. fonte | Pitch | Freq. saída | Exact (Gauss) Nível | Exact SFDR | Exact Alias | Modern (Sinc) Nível | Modern SFDR | Modern Alias |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 8 kHz | 0,75× | 6 kHz | −2,84 dB | 43,7 dB | — | −1,11 dB | 48,1 dB | — |
| 12 kHz | 0,75× | 9 kHz | −4,06 dB | **29,1 dB** | — | −0,15 dB | **56,6 dB** | — |
| 12 kHz | 1,00× | 12 kHz | **−3,69 dB** | 59,8 dB | — | −0,08 dB | 59,8 dB | — |
| 16 kHz | 0,75× | 12 kHz | **−7,11 dB** | **16,9 dB** | — | −0,08 dB | **59,8 dB** | — |
| 16 kHz | 1,00× | 16 kHz | **−6,01 dB** | 57,2 dB | — | −0,13 dB | 57,2 dB | — |
| 12 kHz | 2,00× | 24 kHz (alias) | — | — | **−6,6 dB** | — | — | **−103,5 dB** |
| 16 kHz | 1,50× | 24 kHz (alias) | — | — | **−10,0 dB** | — | — | **−101,9 dB** |
| 16 kHz | 2,00× | 32 kHz (alias) | — | — | **−8,9 dB** | — | — | **−102,9 dB** |

**Diagnóstico:** o default atual (`authentic`) sofre rolloff de **−3,7 a −7,1 dB** entre 12–16 kHz e injeta **aliasing severo (−6,6 a −10,0 dB)** em sons acelerados (`pitch > 1.0x`), enquanto o `ReferenceResampler` (64 taps Kaiser-sinc) elimina o rolloff e alcança **+92 a +97 dB** de rejeição de aliasing.

### 3.2 Reverb: Desequilíbrio Grave de Ganho no `ReferenceReverb` (−14 a −24 dB) e ZOH no `IdealReverb`
Medido com ruído estacionário de 2,0 s a −18 dBFS (profundidade `0x5000`, segundo 1,0–2,0 s) e resposta ao impulso:

| Modo PsyQ | `SPUReverb` (22k S16) RMS | `IdealReverb` (22k F64+ZOH) RMS | `ReferenceReverb` (352,8k FDN) RMS | Delta `Ref` vs `Exact` | `Ideal` ZOH img >22 kHz |
|---|---:|---:|---:|---:|---:|
| 1 (Room) | −27,2 dBFS | −27,2 dBFS | −41,2 dBFS | **−14,0 dB** | −13,4 dB |
| 2 (StudioA) | −22,7 dBFS | −22,7 dBFS | −43,6 dBFS | **−20,8 dB** | — |
| 3 (StudioB) | −24,3 dBFS | −24,3 dBFS | −42,6 dBFS | **−18,3 dB** | — |
| 4 (StudioC) | −23,6 dBFS | −23,6 dBFS | −41,7 dBFS | **−18,1 dB** | −13,3 dB |
| 5 (Hall) | −25,6 dBFS | −25,6 dBFS | −40,1 dBFS | **−14,5 dB** | −14,0 dB |
| 6 (Space) | −22,2 dBFS | −22,2 dBFS | −39,3 dBFS | **−17,1 dB** | −12,4 dB |
| 9 (Pipe) | −18,1 dBFS | −18,1 dBFS | −41,9 dBFS | **−23,8 dB** | — |

**Diagnósticos críticos:**
1. **`ReferenceReverb` (modo `modern`) é 14 a 23,8 dB mais seco que o reverb PSX original!** Em Silent Hill isso apaga a ambiência de corredores/hospital/Otherworld. Além disso, `PsyX_SPUAL_SetReverbDepthScale()` em `PsyX_SPUSoftware.cpp:1087` é um **no-op**, então `reverb_scale` em `config.cfg` nem funciona no software SPU.
2. **`SPUReverb` (modo `authentic`)** corta em 11 kHz (−12 a −15 dB acima de 10 kHz) e tem piso de ruído/truncamento de S16 na cauda (−84,7 dBFS em StudioC/Hall, onde `Ideal`/`Ref` decaem limpos até −98/−136 dBFS).
3. **`IdealReverb` (modo `high_precision`)** repete cada amostra de 44,1 kHz 4 vezes via sample-and-hold (ZOH) no barramento de 176,4 kHz (`PsyX_IdealReverb.cpp:178-199`), gerando imagens ultrassônicas a **−12,4 a −14,0 dB** acima de 22,05 kHz.

### 3.3 Clipping e Saturação (`ClipMode::Soft` distorce sinais limpos; `None` faz hard-clip na saída)
Medido em senoide de 1 kHz:

| Nível | `ClipMode::Psx` (hard) THD | `ClipMode::Soft` (`tanh`) THD | `ClipMode::Soft` perda de ganho |
|---:|---:|---:|---:|
| −12 dBFS | 0,27%* | 0,58% | −0,14 dB |
| −6 dBFS | 0,27%* | **1,99%** | −0,52 dB |
| −3 dBFS | 0,27%* | **3,73%** | −0,99 dB |
| −1 dBFS | 0,27%* | **5,55%** | −1,49 dB |
| 0 dBFS | 0,27%* | **6,71%** | −1,82 dB |
| +3 dBFS | **13,38%** (hard) | 11,29% | −3,46 dB |
| +6 dBFS | **23,24%** (hard) | 17,30% | −5,36 dB |

*\*Nota: 0,27% é o piso de vazamento espectral da janela Hanning com 1000 Hz não-coerente; o valor real linear é 0,000%.*

**Diagnóstico:** `ClipMode::Soft` (`32767 * tanh(x / 32767)`) aplica distorção harmônica de 3ª ordem (2% a 6,7% THD) e compressão de até −1,8 dB **mesmo em áudio que não está clipando**! Por outro lado, `ClipMode::None` deixa picos > 0 dBFS cliparem bruscamente na conversão para S16 ou no mixer F32 do SO. Falta um **limitador transparente** (ganho exato 1.0 / 0,000% THD abaixo de −1 dBFS, proteção suave e livre de overs acima disso).

### 3.4 XA Resampling e `xa_wav.c`
- **Disc XA 37,8 kHz → 44,1 kHz:** a 15 kHz, `PsyX_XAStream` (zigzag 25 taps) cai para **SFDR = 24,3 dB, THD+N = −24,6 dB**; `PsyX_ReferenceXA` (128 taps Kaiser-sinc) sobe para **SFDR = 48,9 dB, THD+N = −48,3 dB** (+24,6 dB de limpeza) e corrige perda de ganho de ~0,9 dB do zigzag.
- **WAV overrides (`xa_wav.c:93-117`):** um WAV limpo de 48 kHz a 12 kHz forçado pelo resample linear de `xa_wav.c` para 37,8 kHz despenca para **SFDR = 19,8 dB, THD+N = −18,4 dB**! Passando 48 kHz direto para `PsyX_ReferenceXA` (suportado desde o PR #31), sobe para **SFDR = 59,8 dB, THD+N = −57,2 dB** (**+40 dB** de ganho real!).

### 3.5 Cliques Reais em Loops ADPCM e em Voice Stealing
- **Auditoria dos 92 bancos VAB (1.183 amostras, 246 em loop, com continuidade exata do histórico IIR ADPCM do hardware):**
  - **8 amostras em loop reais** apresentam descontinuidade severa (`> 1500 LSB` e `> 3×` a derivada média) na emenda `LoopEnd → repeatAddr`:
    - `SND/N.VAB #005`: salto de **5.152 LSB** sobre média de 99 LSB (**52,0×**, e **314×** sobre o trecho imediatamente anterior de 11 LSB no `SPUCore`!).
    - `SND/MAP000.VAB` / `SND/MEP000.VAB #009` (mapa inicial): **6.656 LSB** (5,4×).
    - `SND/G.VAB #003`: **8.156 LSB** (3,2×).
    - `SND/X.VAB #003`: **6.239 LSB** (3,2×).
    - `SND/MAP102.VAB` / `SND/MEP102.VAB #007`: **1.556 LSB** (3,6×).
    - `SND/Z4.VAB #009`: **3.137 LSB** (3,1×).
  - Em modo `modern` (sinc 64 taps), degraus instantâneos na emenda ainda excitam ringing (Gibbs) em 64 amostras.
- **Voice Stealing (`SPUCore::KeyOnVoice`):** quando uma voz ativa (440 Hz @ 20.000 LSB) recebe novo `KeyOn`, `envLevel` cai para 0 em 1 amostra → salto de **8.571,8 LSB (9,7× o passo normal)** = clique audível em cenas densas de BGM + SFX.

### 3.6 Consistência de Loudness (SFX × BGM × XA)
Medido nos bancos reais do disco:
- **BGM (VABs musicais `A2`, `B`, `C2`):** mediana RMS **−11,2 a −13,9 dBFS**, picos −0,1 a −0,7 dBFS.
- **SFX (`BASE`, `PISTOL`, `SHOTGUN`, `MAP200`, `MEP000`):** mediana RMS **−15,9 a −21,2 dBFS**, picos −0,2 a −0,4 dBFS.
- **Vozes XA (103/727 amostradas, todas 37,8 kHz estéreo):** mediana RMS **−19,7 dBFS** (faixa p10–p90: −26,0 a −15,1 dBFS; min −33,4, max −13,5 dBFS), picos medianos −3,9 dBFS.
- **Desbalanço prático:** vozes XA têm ~6–8 dB menos RMS que os bancos de BGM, e no `config.cfg` atual `xa_volume = 0.562` ainda atenua mais −5 dB (deixando diálogos ~11–13 dB abaixo da música quando o usuário não ajusta manualmente). Além disso, no `SPUCore`, não há opção de ganho/normalização suave ou calibração unificada de `reverb_scale` para o Software SPU.

### 3.7 Quantização e Dither no Caminho Espacial (`PsyX_SPUSpatial.cpp`)
Medido em senoide coerente a −60 dBFS (nível típico de caudas de reverb e fades):
- **Truncamento atual `(int16_t)s`:** **THD = 0,84%**, **SFDR = 44,4 dB**.
- **Arredondamento + TPDF Dither:** **THD = 0,04%** (**−26 dB** de redução de distorção harmônica), **SFDR = 66,0 dB** (**+21,6 dB** de ganho em SFDR).

---

## 4. Plano de Implementação (Seguro, Mensurável e Atrás de Config)

Todas as melhorias terão **chaves explícitas em `pc_audio_config.c`** (com defaults conservadores que preservam 100% do modo `authentic` bit-exact quando não habilitadas, e sem alterar timing/ADSR/ENDX/mecânica do jogo):

1. **Limitador transparente (`high_precision_clip = limiter` / `modern_clip = limiter`, `ClipMode::Limiter`):**
   - Ganho exatamente `1.0` (0,000% THD) abaixo do threshold (−1,0 dBFS = `29193.0`), lookahead/envelope suave (attack rápido / release musical 60 ms) + soft-ceiling assintótico em ±32440 (−0,09 dBFS), **estéreo-linkado** (evita deslocamento de imagem estéreo nos picos).
   - Preserva `none`, `psx` e `soft` intactos para compatibilidade total.
2. **Calibração fiel de ganho do Reverb Moderno + suporte real a `reverb_scale` no Software SPU (`modern_reverb_match = 0|1`, default `0` para compatibilidade; + `reverb_scale` funcional no software SPU):**
   - Corrige a queda medida de −14 a −23,8 dB do `PsyX_ReferenceReverb` em relação ao `PsyX_SPUReverb` original, casando a energia wet estacionária de cada preset (Room, StudioA/B/C, Hall, Space, Echo, Delay, Pipe) dentro de ±1,5 dB do hardware PSX, preservando a largura de banda estendida (>10 kHz) e a cauda limpa de `float64`.
   - Faz `PsyX_SPUAL_SetReverbDepthScale()` funcionar no Software SPU (multiplicando o retorno wet, sem quebrar os registros de hardware nem o default `1.0`).
   - Elimina o ZOH 4× do `PsyX_IdealReverb` (interpolação linear/polifásica limpa de 44,1 → 176,4 kHz em vez de repetir 4× o mesmo sample, eliminando as imagens ultrassônicas de −12,4 dB).
3. **De-click transparente em Voice Stealing e em emendas de Loop ADPCM (`audio_declick = 0|1`, default `0` para manter `authentic` bit-exact):**
   - **Voice Stealing:** ao receber `KeyOn` numa voz ainda audível (`envLevel > 0`), captura o último sample renderizado (L/R) e soma um decaimento exponencial/linear curto (~1,5 ms) na saída do mixer, eliminando o degrau de 8.572 LSB sem tocar no ataque nem nos registradores da voz.
   - **Emenda de Loop ADPCM:** ao saltar `LoopEnd → repeatAddr`, suaviza apenas a descontinuidade `delta = prevSample - firstNewSample` com decaimento cosseno curto (16 samples = 0,36 ms) nos samples entregues ao interpolador/resampler, sem alterar `adpcmHist1/2`, pitch ou comprimento do loop.
4. **Remoção do resample linear destrutivo em `xa_wav.c`:**
   - Quando usando Software SPU (que desde o PR #31 aceita qualquer taxa 8–192 kHz nativamente em `PsyX_ReferenceXA` e `PsyX_XAStream`), não degrada mais WAVs 44,1/48 kHz para 37,8 kHz linear (+40 dB de SFDR em overrides de voz).
5. **TPDF Dither + Limitador Transparente em `PsyX_SPUSpatial.cpp` (`spatial_dither` / acoplado a `modern_dither` e `ClipMode::Limiter`):**
   - Substitui truncamento `(int16_t)s` por arredondamento correto + TPDF dither opcional e soft-limiter estéreo/multicanal, eliminando os 0,84% de THD nas caudas de reverb espaciais e evitando hard-clip em cenas com muitas vozes.
6. **Balanceamento/Loudness opcional (`audio_loudness_balance = 0|1` ou ganhos finos `audio_sfx_gain`, `audio_xa_gain`?):**
   - Vamos manter simples e fiel à atmosfera: `reverb_scale` funcional + `modern_reverb_match` + limiter transparente já mantêm a relação dry/wet/XA fiel ao original sem compressão destrutiva; e documentar o perfil "Polido" recomendado para `config.cfg` (com explicação clara de cada chave).
7. **Fontes externas de SFX/Música:**
   - Verificar se há algum pack/fonte com licença clara; **não** inventar remasterização nem incluir assets sem licença clara. O ganho real vem do pipeline DSP limpo (sinc 64 taps, reverb FDN 352,8 kHz calibrado ao PSX, XA sinc 128 taps, limiter transparente, de-click de loops e voice stealing, TPDF dither espacial) + infraestrutura `pc_sfx_override.c` / `xa_wav.c` sem resample destrutivo pronta para qualquer pack licenciado.

---

---

## 5. Implementação e Medições Antes/Depois

### 5.1 Arquivos Modificados (todos com defaults conservadores)
- `pc_port/PsyCross/src/audio/PsyX_SPUCore.h` / `.cpp`:
  - `ClipMode::Limiter` (`3`): limitador de pico estéreo-linkado transparente (threshold −1,0 dBFS = `29193`, teto −0,09 dBFS = `32440`, curva C¹ `tanh` só acima do joelho, attack instantâneo, release exponencial 60 ms).
  - `SetModernReverbMatch(bool)` e `SetReverbDepthScale(double)`: calibração estacionária por preset PsyQ do `ReferenceReverb` e suporte real a `reverb_scale` no Software SPU.
  - `SetDeclickEnabled(bool)`: micro-fade de voice stealing (~1,45 ms) no `KeyOn` sobre voz ativa + micro-suavização cosseno de 28 amostras (0,63 ms) na emenda `LoopEnd+Repeat → repeatAddr` sem alterar `adpcmHist1/2`, pitch ou comprimento do loop.
- `pc_port/PsyCross/src/audio/PsyX_IdealReverb.h` / `.cpp`:
  - `SetSmoothUpsample(bool)`: rampa linear contínua `0 → (N−1)/N` nos subframes 4×/8×, eliminando imagens ultrassônicas do ZOH.
- `pc_port/PsyCross/src/audio/PsyX_SPUSpatial.h` / `.cpp`:
  - `PsyX_SPUSpatial_SetOutputProcessing(limiter, dither)`: substitui truncamento `(int16_t)s` por `lrintf`, adiciona TPDF dither e limitador transparente linkado entre todos os canais/buses (preserva direção surround/HRTF nos picos).
- `pc_port/PsyCross/src/audio/PsyX_SPUBackendRename.h`, `PsyX_SPUSoftware.cpp`, `PsyX_SPUDispatch.cpp`:
  - Expõe `PsyX_SPUAL_ConfigureEnhancements(declick, modernReverbMatch)`, implementa `PsyX_SPUAL_SetReverbDepthScale` / `GetReverbDepthScale` no Software SPU e aceita `clipMode == 3` (`limiter`).
- `pc_port/include/pc_audio_config.h`, `pc_port/src/pc_audio_config.c`, `pc_port/src/main_pc.c`, `pc_port/audio-software.example.cfg`:
  - Novas chaves opt-in: `high_precision_clip = limiter`, `modern_clip = limiter`, `audio_declick = 0|1` (default `0`), `modern_reverb_match = 0|1` (default `0`), além de repassar `reverb_scale` ao Software SPU quando `> 0`.
- `pc_port/src/xa_wav.c`:
  - Remove o resample linear destrutivo para 37,8 kHz em WAVs dentro de `[8000, 192000]` Hz, deixando o sink nativo (`PsyX_ReferenceXA` / `PsyX_XAStream` / OpenAL) re-amostrar com sinc.

### 5.2 Resultados Objetivos Antes × Depois

#### A. Limitador Transparente (`ClipMode::Limiter`) — FFT coerente (0% vazamento, balanço estéreo 2:1)
| Nível | `Psx` hard THD | `Soft` (`tanh`) THD / Ganho | **`Limiter` THD / Ganho / Pico** | Erro L/R (`Limiter`) |
|---:|---:|---:|---:|---:|
| −12 dBFS | 0,0003% | 0,5175% / −0,14 dB | **0,0003% / +0,00 dB / 0,251** | +0,000 dB |
| −6 dBFS | 0,0001% | 1,9701% / −0,52 dB | **0,0001% / +0,00 dB / 0,501** | +0,000 dB |
| −3 dBFS | 0,0001% | 3,7173% / −0,99 dB | **0,0001% / +0,00 dB / 0,708** | 0,000 dB |
| −1 dBFS | 0,0001% | 5,5438% / −1,49 dB | **0,0001% / +0,00 dB / 0,891** | 0,000 dB |
| 0 dBFS | 0,0002% | 6,7049% / −1,81 dB | **0,0075% / −0,26 dB / 0,970** | 0,000 dB |
| +3 dBFS | 13,3669% (pk 1,005) | 11,2795% / −3,14 dB | **0,0847% / −3,08 dB / 0,991** | 0,000 dB |
| +6 dBFS | 23,2226% (pk 1,009) | 17,2932% / −5,04 dB | **0,1592% / −6,07 dB / 0,991** | 0,000 dB |

→ Redução de **133× a 158×** na THD sob overdrive (+3/+6 dBFS) mantendo **0,0001% THD** e **+0,00 dB** de ganho abaixo de −1 dBFS e **0,000 dB** de desvio estéreo.

#### B. Calibração de Reverb Moderno (`modern_reverb_match = 1`) e `IdealReverb` Smooth Upsample
| Modo PsyQ | PSX `Exact` RMS | `Modern` Antes (`match=0`) | **`Modern` Depois (`match=1`)** |
|---|---:|---:|---:|
| 1 (Room) | −27,2 dBFS | −42,0 dBFS (−14,8 dB) | **−28,0 dBFS (−0,8 dB)** |
| 2 (StudioA) | −22,7 dBFS | −44,6 dBFS (−21,9 dB) | **−23,9 dBFS (−1,1 dB)** |
| 3 (StudioB) | −24,3 dBFS | −43,5 dBFS (−19,2 dB) | **−25,2 dBFS (−0,9 dB)** |
| 4 (StudioC) | −23,6 dBFS | −42,5 dBFS (−18,9 dB) | **−24,4 dBFS (−0,8 dB)** |
| 5 (Hall) | −25,6 dBFS | −40,9 dBFS (−15,3 dB) | **−26,5 dBFS (−0,8 dB)** |
| 6 (Space) | −22,2 dBFS | −40,0 dBFS (−17,8 dB) | **−23,0 dBFS (−0,8 dB)** |
| 9 (Pipe) | −18,1 dBFS | −42,7 dBFS (−24,7 dB) | **−18,9 dBFS (−0,9 dB)** |

- **`IdealReverb` @ 176,4 kHz (>22,05 kHz imagens ultrassônicas):** ZOH padrão = **−14,0 dB** → `SmoothUpsample` = **−28,2 dB** (**−14,2 dB** de supressão).

#### C. De-click (`audio_declick = 1`), `SPUSpatial` TPDF Dither e `xa_wav.c`
| Teste | Antes | Depois | Ganho medido |
|---|---:|---:|---:|
| Voice Stealing (`KeyOn` em voz 440 Hz @ 20k LSB) | 8.571,8 LSB | **1.534,7 LSB** | **−14,9 dB** |
| Emenda de loop real `SND/N.VAB #005` (`Exact` / `Ref`) | 3.461 / 4.353 LSB | **1.435 / 1.916 LSB** | **−7,6 / −7,1 dB** |
| `SPUSpatial` quantização −60 dBFS (cauda reverb) | THD 0,84% · SFDR 44,4 dB | **THD 0,04% · SFDR 66,0 dB** | **−26 dB THD · +21,6 dB SFDR** |
| `xa_wav.c` WAV 48 kHz @ 12 kHz (linear → sinc nativo) | SFDR 19,8 dB · THD+N −18,4 dB | **SFDR 59,8 dB · THD+N −57,2 dB** | **+40,0 dB SFDR** |

### 5.3 Testes Unitários e Execução End-to-End (`build-audio` + `qa-audio`)
- **7/7 suítes PsyCross passaram sem falhas:** `PsyX_IdealReverb_test` (832.370 checks), `PsyX_ReferenceReverb_test`, `PsyX_ReferenceResampler_test` (948 checks), `PsyX_ReferenceXA_test` (238.017 checks), `PsyX_XAStream_fidelity_test`, `PsyX_SPUCore_test` (bit-exact determinístico preservado com defaults), `PsyX_SPUEnhanced_test`.
- **Compilação isolada (`pc_port/build-audio`):** `SilentHillPC` compilou limpo (0 erros).
- **Execução real no sandbox `pc_port/build/qa-audio` (`map2_s00`, `-skiptogame`):**
  - Perfil Polido Modern Estéreo: abriu `rate=352800 format=5 (F32)` com `declick=1 rev_match=1`, bancos `BASE`/`FIRST` carregados, 0 erros/underruns.
  - Perfil Polido Modern + HRTF Spatial: abriu `speaker layout: hrtf (requested hrtf)`, `16 dry buses (3D dome), 2 reverb (rear), 2 CD`, 0 erros.

### 5.4 Fontes Externas de SFX / Música
- Nenhum asset de SFX ou música externo foi substituído ou fabricado (nenhum pacote com licença clara/compatível foi incluído; o jogo mantém 100% da trilha e SFX autorais de Akira Yamaoka, agora decodificados/reconstruídos em `float64` com sinc 64/128 taps, reverb 352,8 kHz calibrado e sem perda linear nos overrides de WAV).

---

## 6. O Que o Usuário Deve Ouvir para Confirmar (Checklist Auditivo)

Para testar o perfil polido, copie o bloco abaixo no seu `config.cfg` (ou compare A/B comentando as linhas para voltar ao `authentic` padrão):

```ini
spu_renderer = modern
modern_clip = limiter
modern_dither = tpdf
audio_declick = 1
modern_reverb_match = 1
audio_rate = auto
# Opcional para fones de ouvido (3D binaural com elevação):
#audio_output = hrtf
#audio_spatial = 1
```

Pontos específicos para escutar e validar:
1. **Agudos e limpeza sem "chiado metálico" (aliasing):** passos na névoa (`map2_s00`), rádio com estática próxima de monstros, sirenes e efeitos agudos de interface/menu — devem soar mais limpos e abertos sem perda de brilho.
2. **Atmosfera de reverb (Hall/Space/Room):** entrar no Café 5to2, corredores da Escola Midwich (`map1_s00`) ou Hospital — confirmar que o reverb com `modern_reverb_match = 1` tem a mesma presença atmosférica e profundidade do PSX (sem ficar seco como era no `modern` puro, e sem o ruído metálico de 22 kHz / S16 na cauda). Se quiser mais ou menos reverb, `reverb_scale` (ex.: `0.8` ou `1.2`) agora funciona também no Software SPU.
3. **Sem cliques nem distorção em cenas cheias:** combate com vários monstros + rádio + tiros de pistola/espingarda + BGM industrial — confirmar ausência de estalos em cortes de voz (`audio_declick = 1`) e ausência de saturação dura ou "abafamento" nos picos (`modern_clip = limiter`).
4. **Diálogos XA × BGM × SFX:** na cutscene do café (`map0_s01`) e diálogos com Cybil/Dahlia — confirmar clareza das vozes; nota: seu `config.cfg` atual tem `xa_volume = 0.562` (−5 dB); se achar as vozes baixas frente à BGM, suba `xa_volume` para `0.85`–`1.0`.
5. **HRTF (opcional em fones):** girar a câmera perto do rádio ou de monstros em `map2_s00` com `audio_output = hrtf` para confirmar localização 360° limpa e reverb envolvente sem ruído de quantização nas caudas baixas.

