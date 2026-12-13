# Pegada e animação de itens (`natural_grip`)

Camada procedural, só visual, por cima das animações PSX do Harry. Ela muda a pose desenhada e não toca no que o jogo lê: tempo da coleta, mira, raio do tiro, hitbox, colisão e estado do jogador ficam iguais aos do original. `natural_grip = 0` devolve as poses originais quadro a quadro.

Código: `src/pc_grip.c`, `include/pc_grip.h`. Prints e roteiros: `build/gamedata/qa/grip/` e seção 14 do `CHECKLIST.md`.

## Como o jogo pega e segura (mapa)

- **Coleta comum.** `Event_CommonItemTake` → `Event_ItemTake` (`src/bodyprog/events/events_util.c`): X no gatilho congela o jogador, abre a tela "Yes/No", e no "Yes" `EventState_TakeItem` marca o item como coletado (o modelo some do mundo já atrás da tela) e devolve o controle. Não há animação de pegar no PSX: o Harry fica parado.
- **Mapa de papel.** `Event_PaperMapTake`: o passo 4 registra a coleta com a tela do mapa ainda aberta (`g_PcMapScreenActive`), e a exploração volta sob fade.
- **Gatilho.** `TouchObbFacing`: OBB pequeno (~0,5 m) e `triggerParam0` = direção do objeto em 1/256 de volta; o Harry precisa estar de frente para ele.
- **Arma na mão.** `WorldGfx_HeldItemDraw` (`src/bodyprog/gfx/world_draw.c`) desenha o item no osso `HarryBone_RightHand` (10). A pose de mira/golpe é animação do jogo (`g_Player_EquippedWeaponInfo`: hold/attack/stop). O GLB da arma e seu encaixe são do ITENS 2 (`pc_world_item.c`).
- **Lanterna.** Não tem malha no PSX; a luz sai de `g_SysWork.lightPosition` relativo a `lightBoneCoord` (tronco). **Rádio**: sem malha, só o som.

## O que a camada faz

Tudo acontece em `Pc_GripBegin`, uma vez por quadro, antes do desenho do Harry: copia as matrizes de mundo dos 18 ossos (`s_pose`) e altera a cópia. `Pc_GripBone` entrega essa cópia a quem desenha (corpo stock, malha skinned e item na mão). Nada é escrito de volta em `g_SysWork.playerBoneCoords`.

1. **Alcance da coleta** (`reach`, 0,86 s de jogo a 30 Hz):
   - escolhe o modelo visível mais próximo do tipo coletado (`Pc_GripRememberObjects`, guardado em `Gfx_WorldObjectsDraw`);
   - flexiona as pernas por IK de dois ossos até a altura do item, inclina o tronco na cintura, leva a mão livre (esquerda se a direita tem arma) por IK de dois ossos até o item, e vira a cabeça para ele;
   - curva os dedos na pegada e volta;
   - se o jogador já anda, sai em 0,15 s em vez de agachar por cima do passo;
   - no mapa de papel, espera a tela fechar e o fade terminar.
2. **Item visto na mão** (`pickupProp`): até a mão chegar, o GLB do item é desenhado onde o jogo o desenhava; na pegada ele mantém a orientação e passa a seguir a palma, e some aos 0,69 s ("vai ao bolso"). Usa `Pc_WorldMesh_ItemEmit` com o nome UNQ do item (`Pc_ItemUnq_FromItemId`). O mapa do hospital não ganha cópia, porque a malha `MAP_HIDE` fica a metros da própria origem.
3. **Segurar arma** (`carry`, `Pc_GripCurl`):
   - curvatura dos dedos por arma: pistola 0,89, faca 1, cano 0,94, espingarda 0,83, rifle 0,86;
   - respiração leve (1,6 unidades Q8) que não move a linha de mira;
   - assentamento de 0,24 s ao sacar;
   - recuo quando a munição carregada cai (decai em 0,18 s);
   - no rifle e na espingarda, a mão esquerda fica presa, durante a mira, ao ponto de apoio que tinha no primeiro quadro (no máximo 14 unidades de correção).
4. **Acessórios** (`accessories`, só com `world_items` e `allow_loose_files`, fora da primeira pessoa):
   - lanterna `UNQE0` presa ao peito, no ponto de onde sai a luz do jogo;
   - rádio `UNQE1` no bolso da frente do casaco, com leve balanço ao andar.

## Configuração

```
natural_grip = 1   # config.cfg; 0 = poses originais
```

Padrão do código: `0` (`pc_config.c`). Ligado em `config.cfg` e `build/config.cfg` depois da validação. A chave fica depois de `worldMeshMaxChunks` em `s_PcConfig` (outros agentes acrescentaram campos depois).

## Ganchos fora de `pc_grip.c`

| Arquivo | Gancho |
|---|---|
| `events_util.c` | `Pc_GripPickup(itemId)` em `EventState_TakeItem`; `Pc_GripPickup(PC_GRIP_MAP)` no passo 4 de `Event_PaperMapTake` |
| `world_draw.c` | `Pc_GripRememberObjects` em `Gfx_WorldObjectsDraw`; `Pc_GripBegin`/`Pc_GripEnd` em volta do desenho do Harry; `Pc_GripBone(RightHand)` em `WorldGfx_HeldItemDraw` |
| `bodyprog_bone_80044F14.c` | `Pc_GripBone` por osso em `func_80045534`, só para `g_SysWork.playerBoneCoords` |
| `pc_skin_chara.c` | `Skin_GripWeights` lê `Pc_GripCurl` |

## Ferramentas de QA (novas)

- Console `TP x z [yaw]`: metros e graus (convenção de `map_points.h`). Serve para levar o Harry ao gatilho sem andar.
- Console `FREECAM 1 x y z yaw pitch`: liga a câmera livre já posicionada (metros, +Y para baixo, pitch positivo olha para baixo). Esconde o painel, religa a neblina e não move o Harry. `Pc_FreeCam_Pose` está em `game_main.c`.
- `build-grip/run.py <saida> <mapa> <natural_grip> <PSYX_PAD_AT> <PSYX_CMD_AT> <PSYX_SHOT_AT> [fim]`, com `CFG="k=v;..."` extra para o `config.cfg` do sandbox. Com `PIDSHOT=<s>` captura a janela do próprio processo via `winlist` + `screencapture -l`. Converte os BMP (de cabeça para baixo) em PNG em `build/gamedata/qa/grip/<saida>/` e copia o log.
- `build-grip/sheet.py` (folha de contato) e `build-grip/pair.py` (antes/depois lado a lado; `a:b` compara quadros de tempos diferentes).

## Receitas validadas

Todas com `CFG="control_style=classic"`. Os três X iniciais (6, 8, 10 s) passam pelas telas de entrada.

| Caso | Mapa | Comandos | X da coleta | Quadros |
|---|---|---|---|---|
| Balcão, kit 45 cm | `map3_s00` | `9:god 1,12:tp 27.0 143.6 90,18.1:freecam 1 27.35 -2.5 144.9 180 50` | 15, 18 | `mesa_*` |
| Parede, mapa 1,56 m | `map3_s00` | `9:god 1,12:tp 24.6 143.75 180` | 15, 18, 21 | `parede_*` |
| Chão, kit 4 cm | `map2_s00` | `9:god 1,34:tp -62.52 -33.15 0,41.2:freecam 1 -64.7 -1.25 -32.85 90 14` | 37, 41, 43 | `chao_*`, `chao6` |
| Armas de fogo | `map3_s00` | `build-grip/armas.sh <saida> <0|1>` | — | `armas_*` |
| Arma branca | `map3_s00` | `9:god 1;give pipe;give knife,12:tp 24.9 143.75 270,14:nextmelee,20:nextmelee`, mira `16-18:0200,22-24:0200` | — | `branca_*` |

`map2_s00` começa com monólogo e o tutorial do mapa da cidade; o jogo só fica livre perto de 30 s. A tela de coleta da rua precisa de um X a mais (o texto é datilografado). Para um item ser pego, o yaw do Harry é o oposto do `triggerParam0` do gatilho (kit do hospital 192 → 90°, mapa 0 → 180°).

O tempo de jogo anda em passos fixos de 1/30 s e o fps do QA varia de 10 a 50 com outros agentes na máquina. Por isso o mesmo instante do relógio cai em quadros diferentes entre dois runs; use janelas de captura largas.

## Limitações conhecidas

- Coleta com `control_style = tps`: nos roteiros automáticos o X não disparou a coleta (o gatilho exige o Harry de frente, e a câmera OTS gira o corpo). A camada não depende do estilo, mas só foi vista em `classic`.
- Itens em altura média na rua (capô de carro, 1,08 m): o gesto rodou (log `reach … done`), mas a câmera clássica não mostrou o Harry. Sem print.
- No mapa de papel não há cópia do papel na mão.
- A diferença visível em armas é pequena: as animações de mira do PSX já seguram rifle e espingarda com as duas mãos. O apoio fixo só evita que a mão esquerda escorregue.
- Primeira pessoa: os acessórios são desligados (`g_PcFpsCam`) e a arma continua passando por `Pc_GripBone`. Não houve teste dirigido.
- Log: `[GRIP] pickup item N: reach|no visible model nearby` e `[GRIP] reach start/end (motivo)`. Em falha, lista os candidatos próximos.
