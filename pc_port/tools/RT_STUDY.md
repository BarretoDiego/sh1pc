# Estudo: ray tracing no Mac (agente LUZ, 13/12/2026)

## Resposta curta

Ray tracing real no M4 **é rápido o bastante** (medido abaixo), mas **não compensa agora**. O ganho visual sobre o que já existe (shadow map 8192 da lanterna + SSAO + névoa volumétrica) é pequeno numa cena iluminada quase só pela lanterna e pela névoa. O custo de engenharia da ponte GL→Metal é de semanas. Não implementei RT. Implementei a alternativa por tela (sombras de contato e SSGI em `PsyX_lighting.inc`). As duas também têm pouco efeito visível nas cenas do jogo; detalhes no `CHECKLIST.md`, seção 1.

## (a) O RT que o port já tem

- `PsyCross/src/render/PsyX_rt.cpp` faz RT por **hardware via Vulkan** (`VK_KHR_acceleration_structure` + ray query, shaders em `src/render/rt/*.comp`). Ele divide imagens com o GL via `GL_EXT_memory_object_win32`/`GL_EXT_semaphore_win32`.
- Só compila com `_WIN32` e `vulkan.h` (`#define PSYX_RT_ENABLED`). No Mac, o arquivo vira o stub do fim (`PsyX_RT_Init` → 0), e `Pc_Rt_Available()` em `src/pc_rt.c` devolve 0 fora do Windows. **No Mac nenhum efeito `rt_*` (sombras, AO, GI, reflexos) liga**, com ou sem malhas novas.
- Por que "não liga nas malhas novas", mesmo no Windows:
  - **Casters**: `DrawRt` (`PsyCross/src/gpu/PsyX_GPU.cpp`, ~4376) só registra primitivas PSX e, nos reflexos, skins de personagem (`modernHandle & 0x80000000`). Os draws de `BG/<IPD>.glb` (`0xC0000000`) nunca chamam `PsyX_RT_AddCaster`: não lançam sombra RT nem fecham AO RT.
  - **Mundo estático dos reflexos**: `Rt_WorldUpdate` (`src/pc_rt.c`) percorre os modelos IPD de estoque. Com `world_mesh = 1`, o espelho mostra a geometria antiga.
  - **G-buffer**: os receptores são rasterizados por `DrawSplit`. A malha moderna passa por `GR_DrawModernMesh`, outro shader, sem a saída de receptor.

## (b) Ponte Metal no M4: medição

Micro-benchmark em Swift/Metal, fora do jogo. Fonte em scratch, não versionada. Cena de rua sintética com **350 mil triângulos**, a ordem de grandeza dos ~38 chunks THR residentes. Raios em 1920×1080, `intersector` com `accept_any_intersection` nos raios de sombra e AO:

| Trabalho por pixel | GPU (melhor de 8) |
|---|---|
| construir o BVH (uma vez, 33 MB) | 14,5 ms |
| 1 primário + 1 sombra + 1 AO | **1,75 ms** |
| 1 primário + 2 sombra + 2 AO | 3,00 ms |
| 1 primário + 4 sombra + 4 AO | 5,01 ms |

No jogo, o raio primário sai do depth buffer. Então **1 raio de sombra + 1 de AO** custaria **~1,2–1,5 ms**, mais um denoiser temporal (~0,3–0,5 ms). Isso cabe nos ~3 ms. A cena sintética é mais coerente que a real e a GPU estava ociosa, então trate o número como piso.

## O que custaria fazer de verdade

1. **Interop GL↔Metal.** O Apple GL não tem `GL_EXT_memory_object`. O único caminho é IOSurface:
   - `CGLTexImageIOSurface2D`, só `GL_TEXTURE_RECTANGLE`, profundidade copiada para R32F por um passe GL;
   - `newTextureWithDescriptor:iosurface:` no Metal.
   
   Não há semáforo compartilhado. Ou se paga `glFlush` + espera na CPU por quadro (bolha de 1–3 ms), ou se usa o resultado com 1 quadro de atraso, com ghosting em movimento.
2. **BVH.**
   - Um BLAS por chunk de `pc_world_mesh.c`, a partir dos vértices que já estão na CPU (`WmUnit`), com TLAS por quadro.
   - Harry e NPCs (`pc_skin_chara.c`, até 40 mil triângulos) pedem refit por quadro.
   - Itens e primitivas PSX que sobram (sprites, decals) entram à parte.
3. **Alpha.** Copas, grades e o toldo são MASK. Sem *intersection function* lendo o alpha, eles viram placas que fazem sombra.
4. **Módulo Objective-C++ novo** no PsyCross, mais fallback, config e menus. O `PsyX_rt.cpp` atual não se reaproveita: é todo Vulkan e Win32.

Esforço estimado: **2–4 semanas** para algo robusto. Risco: médio-alto. A sincronização e o ghosting do atraso de 1 quadro são o ponto fraco.

## Recomendação

- **Não implementar agora.** A lanterna já tem shadow map (`flashlight_mode = 3`, `shadow_resolution = 8192`) e ele **já inclui as malhas novas** (`GR_ShadowWorldMesh`). O que o RT acrescentaria seria penumbra física e AO de alcance maior. No visual atual, o gargalo é textura, não sombra (seção 0 do CHECKLIST).
- Se o projeto quiser RT depois: comece por **sombra da lanterna + AO, 1 raio cada, meia resolução, resultado com 1 quadro de atraso**, só com as malhas de mundo de `pc_world_mesh.c` no BVH. É o recorte com melhor relação custo/ganho, e o benchmark mostra que cabe.
