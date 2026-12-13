# monstergen — modelos rigados para monstros e NPCs não humanoides

Ferramentas para trocar a malha de qualquer personagem do jogo (monstro, chefe, NPC)
por um GLB moderno com pele, animado pelos keyframes PSX originais. Só a malha muda:
hitbox, IA, colisão e animação continuam as do jogo.

Os GLB finais de DOG, BIRD e CLD2 (modelagem própria, sem dados do disco) ficam em `pc_port/assets_hq/CHARA/` via Git LFS; o resto da saída vai para scratch ou `pc_port/build/gamedata/load/CHARA/`.

## Convenção SH_RIG (o que o motor lê)

`pc_skin_chara.c` reconhece um GLB como "rig" quando ele tem um nó chamado `SH_RIG`.
Nesse modo o esqueleto do arquivo **é** o esqueleto do jogo, sem retarget:

- glTF em metros, Y para cima. Conversão para o jogo: `game = (x, -y, z) * 256`.
- Cada junta da skin se chama `SH_BONE_<nn>`, onde `nn` é o índice da parte no ILM
  (os dois primeiros dígitos do nome da parte, como em `03NECK`). Juntas com outro nome
  são ignoradas; vértices presos só nelas ficam de fora.
- `inverseBindMatrices` = `C⁻¹ · inverse(matriz de repouso do osso no jogo) · C`,
  com `C = 256 · diag(1,-1,1)`. O motor usa os IBMs para levar cada vértice ao espaço
  local do osso, então os IBMs precisam ser exatos; o TRS dos nós é só para visualização.
- Até 64 ossos por modelo (Floatstinger tem 44 e Twinfeeler 53).
- Até 4 influências por vértice. Vértices cujo peso nos ossos desenhados naquele quadro
  some menos de 0,5 não são desenhados.
- Material PBR do glTF: baseColor, normal e ORM (oclusão em R, rugosidade em G).

O arquivo vai em `gamedata/load/CHARA/<MODELO>.glb`, com o nome do arquivo do
personagem no disco (Groaner = `DOG.glb`, Air Screamer = `BIRD.glb`; ver `CATALOG.md`).

Liga no `config.cfg`:

```
allow_loose_files = 1
chara_rig_models = 1
```

O padrão é `chara_rig_models = 0`. Quem não tem regra humanoide (os monstros) só usa
o caminho rig com essa chave ligada. Uma escolha `-` na tela Character Select para
aquele nome desliga a troca.

## Ferramentas

Todas leem o disco do usuário (`Silent Hill (USA).bin`) e extraem para pasta temporária,
apagada no fim. Rodar Python com `-I`.

| Script | O que faz |
| --- | --- |
| `catalog.py DISC OUT.md [--json J]` | Gera `CATALOG.md`: IDs, mapas, arquivos ILM/ANM, esqueleto e contagem de animações de cada personagem. |
| `skeleton.py DISC NOME OUT.json [--keyframe N] [--anm ANM]` | Exporta o esqueleto de repouso de um personagem num keyframe (ossos, pais, matrizes, centroides das partes). |
| `rigshape.py` | Módulo: cápsulas por osso a partir do esqueleto (usado pelos dois abaixo). |
| `creature.py` (Blender) | Esculpe uma criatura original sobre as cápsulas, faz UV e assa texturas PBR 2K. |
| `build_rig.py SK.json MESH.glb OUT.glb [--albedo --normal --orm --name --falloff]` | Pesa a malha nos ossos do jogo e grava o GLB no formato SH_RIG. |

Exemplo (Groaner):

```
S=<scratch>
python3 -I skeleton.py "$BIN" DOG $S/DOG.json --keyframe 133
/Applications/Blender.app/Contents/MacOS/Blender -b --factory-startup --python-exit-code 1 \
  -P creature.py -- $S/DOG.json $S/dog --seed 7 --tex 2048
python3 -I build_rig.py $S/DOG.json $S/dog/mesh.glb $S/DOG.glb \
  --albedo $S/dog/albedo.png --normal $S/dog/normal.png --orm $S/dog/orm.png --name DOG
```

O keyframe importa: use um quadro em pé. No `DOG.ANM` o quadro 0 é o cão deitado
de lado e o 133 é de pé.

## Pipeline da rodada 2b (SDF, o que está instalado)

`creature.py` (cápsulas) ficou como referência. Os modelos instalados usam:

| Arquivo | Papel |
| --- | --- |
| `sdf.py` | Biblioteca SDF em numpy: `RoundCone`, `Ellipsoid`, `Sphere`, `Membrane` (asa), união/subtração suaves, ruído de valor/fbm, `Body.grid()` e `Body.classify()` (osso dominante e pesos por vértice a partir do SDF de cada osso; partes duras ficam com um osso só). Classes de material: pele, osso, dente, olho. |
| `designs.py` | Um design por modelo, montado só com as posições das juntas: `DESIGNS = {"DOG": dog, "BIRD": bird, "CLD2": child}`. Monstro novo = função nova aqui. |
| `beast.py` (Blender) | SDF → grade → OpenVDB (`import openvdb`, que vem no Blender 5.1) → `VOLUME_TO_MESH` → suavização → decimação → pesos → UV → material procedural → bake no Cycles (albedo 2K, normal/ORM 1K) → `build_rig.write_rig` → renders de revisão. |

```
S=<scratch>; B=/Applications/Blender.app/Contents/MacOS/Blender
python3 -I skeleton.py "$BIN" CLD2 $S/CLD2.json --keyframe 457
$B -b --factory-startup --python-exit-code 1 -P beast.py -- $S/CLD2.json $S/cld \
  --voxel 0.6 --tris 50000 --tex 2048 --seed 5
cp $S/cld/CLD2.glb pc_port/build/gamedata/load/CHARA/CLD2.glb
```

Keyframes em pé usados: DOG 133, BIRD 73, CLD2 457 (`skeleton.py --keyframe`).
O motor só decodifica PNG (`STBI_ONLY_PNG`): não use JPEG nas texturas do GLB.
Validação: renders de `beast.py` + spawn em jogo (`CHECKLIST.md`, seção 7).

## Modelo próprio do usuário

Para usar um modelo próprio, rigue no Blender com juntas `SH_BONE_<nn>` posicionadas no
esqueleto que `skeleton.py` exporta, crie um nó vazio `SH_RIG` e exporte em glTF.
Os IBMs precisam seguir a fórmula acima; o jeito mais simples é passar a malha já
posicionada por `build_rig.py`, que calcula pesos e IBMs.

## Conteúdo

As criaturas que `creature.py` e `beast.py` produzem são originais: formas geradas só das posições
das juntas, com textura procedural. Não são recriações dos designs dos monstros do jogo.
