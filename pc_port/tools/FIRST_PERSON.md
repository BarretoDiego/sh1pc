# Primeira pessoa

Câmera em primeira pessoa do port. Ela **já existia** como o estilo `fps`, um dos quatro estilos de câmera que o F9 alterna (classic → tps → ots → fps). O trabalho desta rodada foi auditar esse estilo, corrigir o que estava quebrado e criar um jeito direto de ligá-lo e desligá-lo. A mecânica do jogo não mudou: dano, acerto, IA, hitbox, tempos e alcance de coleta continuam os do PSX.

Prints: `pc_port/build/gamedata/qa/fps/`. O resumo está em `00_resumo.jpg`; os prints brutos e os logs, em `raw/`. Estado por item: seção 13 de `CHECKLIST.md`.

## Como usar

| O quê | Como |
|---|---|
| Começar em primeira pessoa | `first_person = 1` no `config.cfg` (padrão `0`). Com `1`, o jogo abre em FPS, qualquer que seja o `control_style`. |
| Alternar em jogo | Atalho `key_first_person` (padrão **F7**). Vai para FPS e volta ao último estilo que não era FPS. Funciona só em gameplay. |
| Console | `firstperson` ou `fp`. Faz o mesmo que o atalho. |
| Quick Menu | Página Controles, primeira linha: "First Person" On/Off. |
| Percorrer os quatro estilos | F9 / clique do stick direito (`key_change_cam` / `pad_change_cam`), que já existia. |

Toda troca, pelo atalho, pelo console, pelo Quick Menu ou pelo F9, grava `first_person` no `config.cfg`. O jogo volta como foi deixado.

Na primeira pessoa valem os controles do esquema alternativo (`key_*_altcam`). O mouse e o stick direito movem o olhar.

## Chaves de config

Novas nesta rodada:
- `first_person = 0|1`: abrir em primeira pessoa.
- `key_first_person = F7`: atalho. Aceita qualquer nome de tecla do SDL; `NONE` desliga.

Já existiam e continuam valendo:
- `fps_fov`: FOV vertical em graus. O padrão 71,1 equivale ao H 224 do PSX, sem mudança.
- `fps_head_x`, `fps_head_y`, `fps_head_z`: posição do olho no referencial do corpo, em Q12. Padrão −29, −6836, 919.
- `immersive_fps_head_tracking`: o olhar acompanha a rotação da cabeça animada.
- `fps_melee_swing`: o olho recua quando os braços cruzam a câmera no golpe corpo a corpo.
- `flashlight_follow_aim_fps`, `flashlight_intensity_fps`, `flashlight_size_fps`: lanterna que sai do olho.
- `crosshair_fps_aim_only`, `crosshair*`: mira.
- `mouse_sensitivity`, `controller_sensitivity`, `invert_mouse_y`, `invert_controller_y`: sensibilidade e inversão.
- `tps_camera_collision`: não se aplica ao FPS, porque o olho já fica na cabeça.

## O que já existia (auditoria)

- O estilo `fps`. O olho fica na raiz do Harry mais `fps_head_*`, girado pelo yaw do corpo. Por cima entra o balanço do osso da cabeça, depois de um passa-baixa de τ≈4 s que remove a deriva.
- Mouse look e stick direito, com pitch limitado a ±82°. Parado, o yaw fica a até ±90° do corpo; ao andar, o corpo segue o olhar.
- Cabeça, pescoço e ombros escondidos em FPS (`g_PcHideHarryFpsBody`; ossos 2 e ≥18 no caminho clássico, `hideHead` no skin). O Harry não projeta sombra da lanterna.
- Tiro com mira livre, lançado do olho ao longo do centro da tela. Sem aim assist em FPS. Poses de mira (keyframes 592/597).
- Alcance do gatilho "de frente" (`TouchFacing`) de 2,8 m em FPS, contra 0,8 m. Os gatilhos OBB (portas, itens) continuam com 0,5 m, como no original.
- Cutscenes e cenas com roteiro devolvem a câmera ao jogo (`Pc_ScriptOwnsScene`). Pausa, exame, inventário, mapa, opções e save mantêm o olho no lugar. Nas transições de sala, o olho atravessa o fade de entrada.
- Recuo no golpe corpo a corpo e lanterna saindo do olho.

## O que mudou nesta rodada

1. **Ligar/desligar direto.** `first_person`, `key_first_person` (F7), comando `fp` e linha no Quick Menu. Antes, o único caminho era passar pelos quatro estilos com o F9. Arquivos: `pc_config.c/.h`, `control_style.c/.h`, `pc_quick_options.c`, `pc_console_cmd.c`.
2. **Olho fora da sala ao entrar no mapa (bug).** No primeiro quadro depois do carregamento, as matrizes de osso ainda valem zero. A referência do balanço era semeada com o osso da cabeça na origem, ou seja, com a distância do mapa até a origem. No hospital (`map3_s00`), o olho começava ~141 m fora da sala, a sala aparecia vista de fora no meio da neblina, e a câmera levava dezenas de segundos para voltar (`qa/fps/05_...ANTES`). Agora a cabeça só conta quando está a uma distância plausível do corpo (±1 m na horizontal, 0 a 2,5 m de altura); fora disso, o balanço fica desligado. Na rua (`map2_s00`) o erro era pequeno porque o Harry está perto da origem. Arquivo: `game_main.c`.
3. **Arma fora do quadro ao mirar.** Com o olho na altura da cabeça e a tela 16:9, a pistola erguida ficava abaixo da borda inferior, e nada aparecia ao mirar. Agora, enquanto há uma arma de fogo erguida, o olho desce suavemente até 24 cm, mirando 16 cm acima da mão da arma, como quem encosta a arma no ombro. Só a câmera se move: o tiro já sai desse olho, e pose, hitbox e tempo continuam os do jogo. Arquivo: `game_main.c`.
4. **Sombra preta da pistola na parede.** A pistola GLB nova (`pc_world_item` → `pc_world_mesh`) entrava no passe de sombra da lanterna e ignorava o "sem sombra" do item na mão. Em FPS, isso desenhava uma silhueta enorme na parede à frente (`qa/fps/08_...ANTES`). O item segurado voltou a não projetar sombra, como no caminho stock. Arquivos: `pc_world_mesh.c/.h`, `PsyCross/src/gpu/PsyX_GPU.cpp`.
5. **Interior da cabeça na pausa.** Esconder a cabeça exigia `SysState_Gameplay`. Na pausa, no exame e na coleta, o olho continua dentro da cabeça e mostrava lóbulos escuros. Agora a cabeça fica escondida também nesses estados, e no inventário e na tela de status. Cutscenes e a descida de câmera na entrada de sala continuam devolvendo a cabeça. Arquivo: `world_draw.c`.
6. **Ferramentas de QA sem mouse.** `PSYX_CMD_AT` roda comandos de console em horários marcados; o prefixo `g` conta a partir do primeiro quadro de gameplay. Comandos novos: `PAD <máscara> <s>` (segura botões PSX), `FPSLOOK <yaw> <pitch>` (aponta o olhar relativo ao corpo e loga as posições do Harry, do olho e da cabeça) e `fp`. Arquivos: `pc_console_cmd.c`, `PsyCross/src/pad/PsyX_pad.cpp`, `game_main.c`.

## Verificado (prints em `qa/fps/`)

- Rua `map2_s00`: andar, olhar e mirar com a pistola visível (`01`, `02`, `16`).
- Pausa e inventário sem o interior da cabeça; volta limpa (`03`, `04`, `16`).
- Interior do hospital `map3_s00`, sem arma (`06`; `05` é o antes).
- Corredor escuro `map3_s04`: lanterna (`07`), mira (`09`; `08` é o antes), golpe de faca com mão e lâmina na vista (`10`).
- Porta: encostar e apertar X abre e leva a `map3_s01`, com o olho no lugar já na chegada (`11`, `12`).
- Ida e volta: OTS → FPS → OTS → FPS, sem glitch (`13`, `14`, `15`).

## Limitações e pendências

- **Pegar item** não foi verificado automaticamente. O kit de `map3_s00` fica atrás do balcão, e o gatilho OBB pede que o Harry encoste a 0,5 m. O roteiro com teleporte não chegou lá. O alcance de coleta é o original, de propósito.
- **Item do Quick Menu**: compilado, não navegado em teste.
- **F7**: visto funcionando ao vivo uma vez. A injeção de teclas sintéticas no macOS é instável (o F9 antigo também não passa), então a ida e volta foi provada pelo console, que chama a mesma função.
- **Gamepad e mouse físico**: não testados aqui. A automação só injeta botões do pad PSX.
- **Sem view model separado.** A arma é a do próprio Harry. Em repouso, fica abaixo do quadro; aparece ao mirar e no golpe. Olhando para baixo, aparecem mãos e pernas (`13`).
- **Strafe**: não adicionado. O movimento é o do jogo: o corpo segue o olhar ao andar.
- **Head bob opcional**: não implementado. O olho já acompanha o balanço natural do osso da cabeça.
- **Near clip, z-fighting e SSAO** com as malhas novas encostando na parede: nada errado nos prints, mas sem teste dirigido.
