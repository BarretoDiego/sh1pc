# Créditos e licenças — monstergen

## Ativos de terceiros

Nenhum. Nenhum modelo, textura ou script foi baixado da internet para este pipeline
(rodadas 1, 2 e 2b, até 13/12/2026).

## Fontes avaliadas e não usadas (rodada 2b, 13/12/2026)

| Fonte pedida | Decisão | Motivo |
| --- | --- | --- |
| (a) Modelos de fãs dos monstros de SH1 e de remakes/outros jogos da série | Não usada; nada baixado | São recriações dos designs da Konami (ou ripagens de outros jogos), e a licença de fan art costuma ser incerta ou "não redistribuir". |
| (b) Modelos genéricos CC0/CC-BY | Não usada; nada baixado | Nenhum encaixa nos esqueletos do jogo (cão de 22 ossos, ave de 16, criança de 16) sem retarget, e o resultado seria inferior à modelagem própria, que nasce sobre o esqueleto. |
| (c) Modelagem própria em Blender por script | Usada | `sdf.py` + `designs.py` + `beast.py`. |
| Geração de imagem por IA | Não usada (cota) | Texturas 100% procedurais. Onde a IA ajudaria depois: albedo de pele com microdetalhe (poros, cicatrizes reais) e um normal de alta frequência para o close da cabeça do Stalker e do bico do Air Screamer. |

## O que é gerado e de onde vem

| Item | Origem | Licença / uso | Data |
| --- | --- | --- | --- |
| `DOG.glb` (Groaner, "cão oco"), `BIRD.glb` (Air Screamer, "planador carniceiro"), `CLD2.glb` (Stalker, "homúnculo de cinza") | `beast.py` sobre os designs de `designs.py`. A forma vem só das posições das juntas do esqueleto do jogo; nenhuma malha, textura ou arte do jogo é copiada. | Original deste projeto, uso local. | 13/12/2026 |
| Malhas da rodada 1 (`creature.py`) | Cápsulas sobre as juntas. Substituídas na 2b; backup em `gamedata/qa/monstros2/backup/DOG.glb`. | Original deste projeto. | 12/12/2026 |
| Texturas PBR (albedo 2K, normal e ORM 1K, PNG) | Assadas no Cycles a partir de nós procedurais do Blender (Noise, Voronoi, Wave, Bump). | Original deste projeto. | 13/12/2026 |
| Esqueleto e animação | Lidos em tempo de execução do disco do próprio usuário (`CHARA/*.ILM`, `ANIM/*.ANM`). Não são redistribuídos. | Uso local, com o disco do usuário. | — |
| Blender 5.1 (com OpenVDB embutido) | Ferramenta usada para gerar; não vai junto. | GPL / MPL-2.0 (OpenVDB). | — |

## Sem ripagem nem recriação de personagens

Não há modelo ripado de outro jogo e nenhum fan model baixado. Também não há remodelagem dos
designs dos monstros ou NPCs da Konami: `refine.py` e `sculpt.py` (rodada 2, Codex) esculpiam
sobre a malha do disco, ou seja, recriavam o Groaner, e não foram usados no que está instalado.
Os NPCs humanos (Dahlia, Alessa, Cheryl, Kaufmann) não foram remodelados pelo mesmo motivo.
As criaturas são substitutos originais montados sobre o esqueleto do jogo. Quem quiser usar um
modelo próprio segue a convenção SH_RIG do `README.md` e mantém o arquivo fora do git.
