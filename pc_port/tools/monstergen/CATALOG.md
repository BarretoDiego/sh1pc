# Catálogo de monstros, chefes e NPCs (SH1)

Gerado por `pc_port/tools/monstergen/catalog.py` a partir do decomp (`src/bodyprog/sys/chara_data_info.c`, `src/maps/*/…_header.c`, `chara_spawns.h`) e dos ILM/ANM lidos do disco do usuário. Nada do disco é gravado aqui além de nomes e contagens.

Colunas: **ID** = `e_CharaId`; **Arquivos** = modelo/animação/textura; **Partes** = modelos rígidos do ILM (os 2 primeiros dígitos do nome = osso); **Ossos ANM** = `boneCount` do ANM; **Quadros** = keyframes no ANM; **Tris** = triângulos do ILM (quad = 2); **Mapas** = overlays que carregam a rotina de update (`charaUpdateFuncs`) — `*` quando o mapa também o lista em `charaGroupIds`, com nº de spawns.

| ID | Personagem | Tipo | Arquivos | Partes | Ossos ANM | Quadros | Tris | Mapas |
|---|---|---|---|---|---|---|---|---|
| 2 | AirScreamer | monstro/chefe | BIRD.ILM BIRD.ANM REBIRD.TIM | 16 | 17 | 524 | 228 | chara_global, map0_s01, map2_s00*(15), map2_s02*(9), map4_s02, map5_s01*, map6_s00 |
| 3 | NightFlutter | monstro/chefe | BD2.ILM BIRD.ANM BD2.TIM | 16 | 17 | 524 | 232 | chara_global, map0_s01, map2_s00, map2_s02, map4_s02*(16), map5_s01, map6_s00* |
| 4 | Groaner | monstro/chefe | DOG.ILM DOG.ANM DOG.TIM | 22 | 23 | 397 | 250 | chara_global, map2_s00*(15), map2_s02*(9), map4_s02, map5_s01*(10), map6_s00 |
| 5 | Wormhead | monstro/chefe | DG2.ILM DOG.ANM DG2.TIM | 23 | 23 | 397 | 264 | chara_global, map2_s00, map2_s02, map4_s02*, map5_s01, map6_s00*(16) |
| 6 | LarvalStalker | monstro/chefe | CLD1.ILM CLD1.ANM CLD1.TIM | 12 | 13 | 201 | 158 | chara_global, map1_s00*(3), map1_s01*(4), map6_s04*(6) |
| 7 | Stalker | monstro/chefe | CLD2.ILM CLD2.ANM CLD2.TIM | 16 | 16 | 507 | 255 | chara_global, map0_s00, map1_s00, map1_s01, map1_s02, map1_s03, map5_s02, map6_s03, map6_s04, map7_s02*(15) |
| 8 | GreyChild | monstro/chefe | CLD3.ILM CLD2.ANM CLD3.TIM | 16 | 16 | 507 | 255 | chara_global, map0_s00, map1_s00*(14), map1_s01*(16), map1_s02*(16), map1_s03*(16), map5_s02, map6_s03, map6_s04*(2), map7_s02 |
| 9 | Mumbler | monstro/chefe | CLD4.ILM CLD2.ANM CLD4.TIM | 15 | 16 | 507 | 256 | chara_global, map0_s00, map1_s00, map1_s01, map1_s02, map1_s03, map5_s02, map6_s03*(7), map6_s04, map7_s02 |
| 10 | HangedScratcher | monstro/chefe | SLT.ILM SLT.ANM SLT.TIM | 19 | 20 | 293 | 202 | chara_global, map5_s00*(16), map6_s03*(13) |
| 11 | Creeper | monstro/chefe | COC.ILM COC.ANM COC.TIM | 25 | 26 | 132 | 170 | chara_global, map1_s02*(10), map1_s03*(9), map3_s01*(3), map3_s02*, map3_s05*, map5_s00*(13) |
| 12 | Romper | monstro/chefe | JACK.ILM JACK.ANM JACK.TIM | 15 | 16 | 163 | 268 | chara_global, map2_s02*, map4_s02*(16), map5_s01*(13), map6_s00*(16) |
| 13 | Chicken | monstro/chefe | CKN.ILM CKN.ANM CKN.TIM | 20 | 20 | 247 | 762 | chara_global |
| 14 | SplitHead | monstro/chefe | FAT.ILM FAT.ANM FAT.TIM | 35 | 25 | 202 | 550 | chara_global, map1_s05*(1), map1_s06* |
| 15 | Floatstinger | monstro/chefe | MTH.ILM MTH.ANM MOTH.TIM | 50 | 44 | 255 | 674 | chara_global, map4_s05*(1) |
| 16 | PuppetNurse | monstro/chefe | PRS.ILM PRS.ANM PRS.TIM | 29 | 22 | 578 | 836 | chara_global, map3_s03*(15), map3_s04, map3_s05*(11), map7_s01 |
| 17 | DummyNurse | monstro/chefe | DUMMY.ILM DUMMY.ANM | 1 | 2 | 1 | 1 | chara_global, map3_s03*(3), map3_s04, map3_s05*, map7_s01 |
| 18 | PuppetDoctor | monstro/chefe | PRSD.ILM PRS.ANM PRSD.TIM | 29 | 22 | 578 | 800 | chara_global, map3_s03, map3_s04*(6), map3_s05, map7_s01 |
| 19 | DummyDoctor | monstro/chefe | DUMMY.ILM DUMMY.ANM | 1 | 2 | 1 | 1 | map3_s03, map3_s04*, map3_s05, map7_s01 |
| 20 | Twinfeeler | monstro/chefe | WRM.ILM WRM.ANM WORM.TIM | 55 | 53 | 522 | 620 | map4_s03*(3) |
| 21 | Bloodsucker | monstro/chefe | ROD.ILM ROD.ANM ROD.TIM | 15 | 15 | 263 | 262 | map3_s03*, map7_s02 |
| 22 | Incubus | monstro/chefe | BOS.ILM BOS.ANM BOS.TIM | 24 | 23 | 339 | 547 | map7_s03 |
| 23 | Unknown23 | monstro/chefe | MAR.ILM MAR.ANM MAR.TIM | 25 | 24 | 133 | 622 | map7_s03 |
| 24 | MonsterCybil | monstro/chefe | MSB.ILM MSB.ANM MSB.TIM | 22 | 18 | 374 | 800 | map6_s04 |
| 25 | LockerDeadBody | NPC/cutscene | DEAD.ILM DEAD.ANM DEAD.TIM | 6 | 7 | 17 | 300 | map1_s03* |
| 26 | Cybil | NPC/cutscene | SIBYL.ILM SBL.ANM SIBYL.TIM | 22 | 18 | 404 | 800 | map0_s01, map4_s01, map6_s01, map7_s03 |
| 27 | EndingCybil | NPC/cutscene | SIBYL.ILM SBL2.ANM SIBYL.TIM | 22 | 18 | 372 | 800 | map0_s01, map4_s01, map6_s01, map7_s03 |
| 28 | Cheryl | NPC/cutscene | SRL.ILM SRL.ANM SRL.TIM | 20 | 18 | 56 | 754 | map0_s00 |
| 29 | Cat | NPC/cutscene | CAT.ILM CAT.ANM CAT.TIM | 19 | 19 | 44 | 304 | map1_s01 |
| 30 | Dahlia | NPC/cutscene | DARIA.ILM DA.ANM DARIA.TIM | 22 | 18 | 396 | 736 | map2_s01, map3_s06, map6_s01, map6_s04, map7_s02, map7_s03 |
| 31 | EndingDahlia | NPC/cutscene | DARIA.ILM DA2.ANM DARIA.TIM | 22 | 18 | 313 | 736 | map2_s01, map3_s06, map6_s01, map6_s04, map7_s02, map7_s03 |
| 32 | Lisa | NPC/cutscene | LISA.ILM LS.ANM LISA.TIM | 23 | 21 | 619 | 816 | map3_s04, map4_s04, map7_s00*, map7_s01, map7_s02 |
| 33 | BloodyLisa | NPC/cutscene | BLISA.ILM BLS.ANM BLISA.TIM | 23 | 21 | 101 | 816 | map7_s01, map7_s02, map7_s03 |
| 34 | Alessa | NPC/cutscene | AR.ILM AR.ANM AR.TIM | 21 | 20 | 342 | 803 | map3_s02*, map6_s02, map6_s04, map7_s03 |
| 35 | GhostChildAlessa | NPC/cutscene | TAR.ILM TAR.ANM TAR.TIM | 19 | 18 | 138 | 772 | map7_s01, map7_s02 |
| 36 | Incubator | NPC/cutscene | MAR.ILM MAR.ANM MAR.TIM | 25 | 24 | 133 | 622 | map7_s03 |
| 37 | BloodyIncubator | NPC/cutscene | BAR.ILM BAR.ANM BAR.TIM | 25 | 24 | 383 | 622 | map7_s03 |
| 38 | Kaufmann | NPC/cutscene | KAU.ILM KAU.ANM KAU.TIM | 23 | 18 | 421 | 870 | map3_s00*, map5_s02, map5_s03, map7_s02, map7_s03 |
| 39 | EndingKaufmann | NPC/cutscene | KAU.ILM KAU2.ANM KAU.TIM | 23 | 18 | 263 | 870 | map3_s00, map5_s02, map5_s03, map7_s02, map7_s03 |
| 40 | Flauros | NPC/cutscene | BFLU.ILM BFLU.ANM BFLU.TIM | 10 | 11 | 81 | 139 | map6_s04 |
| 41 | LittleIncubus | NPC/cutscene | LITL.ILM LITL.ANM LITL.TIM | 10 | 11 | 81 | 162 | map7_s03 |
| 42 | GhostDoctor | NPC/cutscene | DOC.ILM DOC.ANM DOC.TIM | 18 | 18 | 16 | 450 | map7_s02 |
| 43 | Parasite | NPC/cutscene | ICU.ILM ICU.ANM ICU.TIM | 7 | 8 | 71 | 144 | map6_s04 |

## Esqueletos

Partes do ILM (nome → osso) e pais do ANM (`parent` por osso; -1 = raiz).

### AirScreamer — `CHARA/BIRD.ILM` + `ANIM/BIRD.ANM`

- Partes (16): `01CHEST_`, `02TAIL`, `03LLEG1`, `04LLEG2`, `05LFOOT`, `06RLEG1`, `07RLEG2`, `08RFOOT`, `09NECK`, `10HEAD`, `11JOE`, `12LARM1`, `13LARM2`, `14RARM1`, `15RARM2`, `16HIP_TC`
- Pais (17 ossos): 0→-1 1→0 2→16 3→16 4→3 5→4 6→16 7→6 8→7 9→1 10→9 11→10 12→1 13→12 14→1 15→14 16→0
- Materiais: `REBIRD`

### NightFlutter — `CHARA/BD2.ILM` + `ANIM/BIRD.ANM`

- Partes (16): `01CHEST_`, `02TAIL`, `03LLEG1`, `04LLEG2`, `05LFOOT`, `06RLEG1`, `07RLEG2`, `08RFOOT`, `09NECK`, `10HEAD`, `11JOE`, `12RARM1`, `13RARM2`, `14RARM1`, `15RARM2`, `16HIP_TC`
- Pais (17 ossos): 0→-1 1→0 2→16 3→16 4→3 5→4 6→16 7→6 8→7 9→1 10→9 11→10 12→1 13→12 14→1 15→14 16→0
- Materiais: `BD2`

### Groaner — `CHARA/DOG.ILM` + `ANIM/DOG.ANM`

- Partes (22): `01HIP_TC`, `02CHEST_`, `03NECK`, `04HEAD`, `05JOE`, `06RHLEG`, `07RMLEG`, `08RLLEG`, `09RFOOT`, `10LHLEG`, `11LMLEG`, `12LLLEG`, `13LFOOT`, `14TAIL`, `15LHIEG`, `16LMLEG`, `17LLLEG`, `18LFOOT`, `19RHLEG`, `20RMLEG`, `21RLLEG`, `22RFOOT`
- Pais (23 ossos): 0→-1 1→0 2→0 3→2 4→3 5→4 6→2 7→6 8→7 9→8 10→2 11→10 12→11 13→12 14→1 15→1 16→15 17→16 18→17 19→1 20→19 21→20 22→21
- Materiais: `DOG`

### Wormhead — `CHARA/DG2.ILM` + `ANIM/DOG.ANM`

- Partes (23): `01HIP_TC`, `02CHEST_`, `03NECK`, `03NECK2`, `04HEAD`, `05JOE`, `06RHLEG`, `07RMLEG`, `08RLLEG`, `09RFOOT`, `10LHLEG`, `11LMLEG`, `12LLLEG`, `13LFOOT`, `14TAIL`, `15LHLEG`, `16LMLEG`, `17LLLEG`, `18LFOOT`, `19RHLEG`, `20RMLEG`, `21RLLEG`, `22RFOOT`
- Pais (23 ossos): 0→-1 1→0 2→0 3→2 4→3 5→4 6→2 7→6 8→7 9→8 10→2 11→10 12→11 13→12 14→1 15→1 16→15 17→16 18→17 19→1 20→19 21→20 22→21
- Materiais: `DG2`

### LarvalStalker — `CHARA/CLD1.ILM` + `ANIM/CLD1.ANM`

- Partes (12): `01BODY_T`, `02HEAD`, `03LLEG1`, `04LLEG2`, `05LFOOT`, `06RLEG1`, `07RLEG2`, `08RFOOT`, `09RARM1`, `10RARM2`, `11LARM1`, `12LARM2`
- Pais (13 ossos): 0→-1 1→0 2→1 3→1 4→3 5→4 6→1 7→6 8→7 9→1 10→9 11→1 12→11
- Materiais: `CLD1`

### Stalker — `CHARA/CLD2.ILM` + `ANIM/CLD2.ANM`

- Partes (16): `01HIP_TC`, `02CHEST_`, `03HEAD`, `04RARM1`, `05RARM2`, `06RHAND`, `06RHAND2`, `07LARM1`, `08LARM2`, `09LHAND`, `10RLEG1`, `11RREG2`, `12RFOOT`, `13LLEG1`, `14LLEG2`, `15LFOOT`
- Pais (16 ossos): 0→-1 1→0 2→0 3→2 4→2 5→4 6→5 7→2 8→7 9→8 10→1 11→10 12→11 13→1 14→13 15→14
- Materiais: `CLD2`

### GreyChild — `CHARA/CLD3.ILM` + `ANIM/CLD2.ANM`

- Partes (16): `01HIP_TC`, `02CHEST_`, `03HEAD`, `04RARM1`, `05RARM2`, `06RHAND`, `06RHAND2`, `07LARM1`, `08LARM2`, `09LHAND`, `10RLEG1`, `11RREG2`, `12RFOOT`, `13LLEG1`, `14LLEG2`, `15LFOOT`
- Pais (16 ossos): 0→-1 1→0 2→0 3→2 4→2 5→4 6→5 7→2 8→7 9→8 10→1 11→10 12→11 13→1 14→13 15→14
- Materiais: `CLD3`

### Mumbler — `CHARA/CLD4.ILM` + `ANIM/CLD2.ANM`

- Partes (15): `01HIP_TC`, `02CHEST_`, `03HEAD`, `04RARM1`, `05RARM1`, `06RHAND`, `07LARM1`, `08LARM2`, `09LHAND`, `10RLEG1`, `11RREG2`, `12RFOOT`, `13LLEG1`, `14LLEG2`, `15LFOOT`
- Pais (16 ossos): 0→-1 1→0 2→0 3→2 4→2 5→4 6→5 7→2 8→7 9→8 10→1 11→10 12→11 13→1 14→13 15→14
- Materiais: `CLD4`

### HangedScratcher — `CHARA/SLT.ILM` + `ANIM/SLT.ANM`

- Partes (19): `01CHEST_`, `02HIP_TC`, `03NECK`, `04HEAD`, `05MOUTH`, `06RARM1`, `07RARM2`, `08RHAND`, `09RNAIL`, `10LARM1`, `11LARM2`, `12LHAND`, `13LNAIL`, `14LLEG1`, `15LLEG2`, `16LFOOT`, `17RLEG1`, `18RLEG2`, `19RFOOT`
- Pais (20 ossos): 0→-1 1→0 2→0 3→1 4→3 5→4 6→1 7→6 8→7 9→8 10→1 11→10 12→11 13→12 14→2 15→14 16→15 17→2 18→17 19→18
- Materiais: `SLT`

### Creeper — `CHARA/COC.ILM` + `ANIM/COC.ANM`

- Partes (25): `01HEAD_T`, `02CHEST_`, `03RHAND1`, `04RHAND2`, `05RHAND3`, `06LHAND1`, `07LHAND2`, `08LHAND3`, `09MOUTH1`, `10MOUTH2`, `11MOUTH3`, `12RTAIL`, `13LTAIL`, `14LLEGA1`, `15LLEGA2`, `16RLEGB1`, `17RLEGB2`, `18RLEGA1`, `19RLEGA2`, `20LLEGC1`, `21LLEGC2`, `22LLEGB1`, `23LLEGB2`, `24RLEGC1`, `25RLEGC2`
- Pais (26 ossos): 0→-1 1→0 2→0 3→1 4→3 5→4 6→1 7→6 8→7 9→2 10→9 11→10 12→2 13→2 14→2 15→14 16→2 17→16 18→2 19→18 20→2 21→20 22→2 23→22 24→2 25→24
- Materiais: `COC`

### Romper — `CHARA/JACK.ILM` + `ANIM/JACK.ANM`

- Partes (15): `01CHEST_`, `02HIP_TC`, `03HEAD`, `04LARM1`, `05LARM2`, `06LHAND`, `07RARM1`, `08RARM2`, `09RHAND`, `10LLEG1`, `11LLEG2`, `12LFOOT`, `13RLEG1`, `14RLEG2`, `15RFOOT`
- Pais (16 ossos): 0→-1 1→0 2→0 3→1 4→1 5→4 6→5 7→1 8→7 9→8 10→2 11→10 12→11 13→2 14→13 15→14
- Materiais: `JACK`

### Chicken — `CHARA/CKN.ILM` + `ANIM/CKN.ANM`

- Partes (20): `01STOMC_`, `02CHEST`, `03NECK2`, `03NECK3`, `04NECK1`, `05HEAD`, `06LIP`, `07RWING1`, `08RWING2`, `09LWING1`, `10LWING2`, `11HIP_TC`, `12LLEG1`, `13LLEG2`, `14LFOOT1`, `15LFOOT2`, `16RLEG1`, `17RLEG2`, `18RFOOT1`, `19RFOOT2`
- Pais (20 ossos): 0→-1 1→0 2→1 3→2 4→3 5→4 6→5 7→2 8→7 9→2 10→9 11→0 12→11 13→12 14→13 15→14 16→11 17→16 18→17 19→18
- Materiais: `CKN`

### SplitHead — `CHARA/FAT.ILM` + `ANIM/FAT.ANM`

- Partes (35): `01HIP_TC`, `02CHEST1`, `02CHEST2`, `03RLEG1`, `04RLEG2`, `05RFOOT1`, `06RFOOT2`, `07LLEG1`, `08LLEG2`, `09LFOOT1`, `10LFOOT2`, `11LARM1`, `12LARM2`, `13LNAIL`, `14RARM1`, `15RARM2`, `16RNAIL`, `02CHEST3`, `17RHEAD1`, `18RHEAD2`, `19RHEAD3`, `20RHEAD4`, `21LHEAD1`, `22LHEAD2`, `23LHEAD3`, `24LHEAD4`, `02CHEST4`, `17RHEAD5`, `18RHEAD6`, `19RHEAD7`, `20RHEAD8`, `21LHEAD5`, `22LHEAD6`, `23LHEAD7`, `24LHEAD8`
- Pais (25 ossos): 0→-1 1→0 2→0 3→1 4→3 5→4 6→5 7→1 8→7 9→8 10→9 11→2 12→11 13→12 14→2 15→14 16→15 17→2 18→17 19→18 20→19 21→2 22→21 23→22 24→23
- Materiais: `FAT`

### Floatstinger — `CHARA/MTH.ILM` + `ANIM/MTH.ANM`

- Partes (50): `01HIP1_T`, `02HIP2`, `03HIP3`, `04HIP4`, `05TAIL_T`, `06CHEST1`, `06CHEST2`, `07HEAD`, `08MOUTH1`, `09MOYTH2`, `10LANTN1`, `11LANTN2`, `12RANTN1`, `13RANTN2`, `14RHAND1`, `14RHAND2`, `15RHAND2`, `16RHAND3`, `17LHAND1`, `17LHAND2`, `18LHAND2`, `19LHAND3`, `20RHAND4`, `20RHAND5`, `21RHAND5`, `22RHAND6`, `23LHAND1`, `23LHAND5`, `24LHAND2`, `25LHAND3`, `26LHAND7`, `26LHAND8`, `27LHAND8`, `28LHAND9`, `29RHAND7`, `29RHAND8`, `30RHAND8`, `31RHAND9`, `32LWING1`, `33LWING2`, `34LWING3`, `35LWING4`, `36LWING5`, `37LWING6`, `38RWING1`, `39RWING2`, `40RWING3`, `41RWING4`, `42RWING5`, `43RWING6`
- Pais (44 ossos): 0→-1 1→0 2→1 3→2 4→3 5→4 6→0 7→6 8→7 9→8 10→7 11→10 12→7 13→12 14→6 15→14 16→15 17→6 18→17 19→18 20→6 21→20 22→21 23→6 24→23 25→24 26→6 27→26 28→27 29→6 30→29 31→30 32→6 33→32 34→33 35→6 36→35 37→36 38→6 39→38 40→39 41→6 42→41 43→42
- Materiais: `MOTH`

### PuppetNurse — `CHARA/PRS.ILM` + `ANIM/PRS.ANM`

- Partes (29): `01CHEST2`, `01CHEST_`, `02HEAD1`, `02HEAD2`, `02HEAD3`, `02NECK1`, `02NECK2`, `02NECK3`, `03LSHOUL`, `04LJOU`, `05LZEN`, `06LHAND`, `07RSHOUL`, `08RJOU`, `09RZEN`, `10RHAND`, `10RHAND2`, `11HIP_TC`, `12LMOMO`, `13LSUNE`, `14LFOOT`, `15RMOMO`, `16RSUNE`, `17RFOOT`, `18BODY1`, `19BODY2`, `19BODY3`, `20BODY4`, `21HEAD5`
- Pais (22 ossos): 0→-1 1→0 2→1 3→1 4→3 5→4 6→5 7→1 8→7 9→8 10→9 11→0 12→11 13→12 14→13 15→11 16→15 17→16 18→1 19→18 20→19 21→20
- Materiais: `PRS`

### DummyNurse — `CHARA/DUMMY.ILM` + `ANIM/DUMMY.ANM`

- Partes (1): `01GRID`
- Pais (2 ossos): 0→-1 1→0
- Materiais: 

### PuppetDoctor — `CHARA/PRSD.ILM` + `ANIM/PRS.ANM`

- Partes (29): `01CHEST2`, `01CHEST_`, `02HEAD1`, `02HEAD2`, `02HEAD3`, `02NECK1`, `02NECK2`, `02NECK3`, `03LSYOUL`, `04LJOU`, `05LZEN`, `06LHAND`, `07RSYOUL`, `08RJOU`, `09RZEN`, `10RHAND`, `10RHAND2`, `11HIP_TC`, `12LMOMO`, `13LSUNE`, `14LFOOT`, `15RMOMO`, `16RSUNE`, `17RFOOT`, `18BODY1`, `19BODY2`, `19BODY3`, `20BODY4`, `21HEAD5`
- Pais (22 ossos): 0→-1 1→0 2→1 3→1 4→3 5→4 6→5 7→1 8→7 9→8 10→9 11→0 12→11 13→12 14→13 15→11 16→15 17→16 18→1 19→18 20→19 21→20
- Materiais: `PRSD`

### Twinfeeler — `CHARA/WRM.ILM` + `ANIM/WRM.ANM`

- Partes (55): `01CHEST1`, `02HIP1_T`, `02HIP2_T`, `03HIP3`, `04HIP4`, `04HIP7`, `05HIP5`, `06HIP6`, `07LTAIL1`, `08LTAIL2`, `09RTAIL1`, `10RTAIL2`, `11CHEST2`, `11CHEST3`, `12CHEST3`, `13CHEST4`, `14HEAD`, `15LTUSK`, `16RTUSK`, `17RHORN1`, `18RHORN2`, `19LHORN1`, `20LHORN2`, `21LHAND5`, `22LHAND6`, `23RHAND5`, `24RHAND6`, `25LHAND3`, `26LHAND4`, `27RHAND3`, `28RHAND4`, `29RHAND1`, `30RHAND2`, `31LHAND1`, `32LHAND2`, `33LHAND7`, `34LHAND8`, `35RHAND7`, `36RHAND8`, `37LHAND9`, `38LHAND1`, `39RHAND9`, `40RHAND1`, `41LHAND1`, `42LHAND1`, `43RHAND1`, `44RHAND1`, `45LHAND1`, `46LHAND1`, `47RHAND1`, `48RHAND1`, `49LHAND1`, `50LHAND1`, `51RHAND1`, `52RHAND1`
- Pais (53 ossos): 0→-1 1→0 2→0 3→2 4→3 5→4 6→5 7→6 8→7 9→6 10→9 11→1 12→11 13→12 14→13 15→14 16→14 17→14 18→17 19→14 20→19 21→1 22→21 23→1 24→23 25→11 26→25 27→11 28→27 29→12 30→29 31→12 32→31 33→2 34→33 35→2 36→35 37→3 38→37 39→3 40→39 41→4 42→41 43→4 44→43 45→5 46→45 47→5 48→47 49→6 50→49 51→6 52→51
- Materiais: `WORM`

### Bloodsucker — `CHARA/ROD.ILM` + `ANIM/ROD.ANM`

- Partes (15): `01ARM1_T`, `02ARM2`, `02ARMA`, `03ARM3`, `04ARM4`, `05ARM5`, `06ARM6`, `07ARM7`, `08ARM8`, `09ARM9`, `10ARM10`, `11ARM11`, `12ARM12`, `13ARM13`, `14ARM14`
- Pais (15 ossos): 0→-1 1→0 2→1 3→2 4→3 5→4 6→5 7→6 8→7 9→8 10→9 11→10 12→11 13→12 14→13
- Materiais: `ROD`

### Incubus — `CHARA/BOS.ILM` + `ANIM/BOS.ANM`

- Partes (24): `01CHEST_`, `02HIP2_T`, `02HIP_TC`, `03HEAD`, `03HEAD2`, `04MOUTH`, `05LARM1`, `06LARM2`, `07LHAND`, `08RARM1`, `09RARM2`, `10RHAND`, `11LWING1`, `12LWING2`, `13LWING3`, `14RWING1`, `15RWING2`, `16RWING3`, `17LLEG1`, `18LLEG2`, `19LFOOT`, `20RLEG1`, `21RLEG2`, `22RFOOT`
- Pais (23 ossos): 0→-1 1→0 2→0 3→1 4→3 5→1 6→5 7→6 8→1 9→8 10→9 11→1 12→11 13→12 14→1 15→14 16→15 17→2 18→17 19→18 20→2 21→20 22→21
- Materiais: `BOS`

### Unknown23 — `CHARA/MAR.ILM` + `ANIM/MAR.ANM`

- Partes (25): `01CHEST2`, `01CHEST_`, `02HEAD1`, `02NECK`, `03LSHOUL`, `04LJOU`, `05LZEN`, `06LHAND`, `07RSHOUL`, `08RJOU`, `09RZEN`, `10RHAND`, `11HIP_TC`, `12LMOMO`, `13LSUNE`, `14LFOOT`, `15RMOMO`, `16RSUNE`, `17RFOOT`, `18HAIR1`, `19HAIR2`, `20LSODE1`, `21LSODE2`, `22RSODE1`, `23RSODE2`
- Pais (24 ossos): 0→-1 1→0 2→1 3→1 4→3 5→4 6→5 7→1 8→7 9→8 10→9 11→0 12→11 13→12 14→13 15→11 16→15 17→16 18→2 19→18 20→5 21→20 22→9 23→22
- Materiais: `MAR`

### MonsterCybil — `CHARA/MSB.ILM` + `ANIM/MSB.ANM`

- Partes (22): `06LHAND`, `06LGUN`, `10RHAND`, `10RGUN`, `01CHEST_`, `02HEAD1`, `02NECK`, `03LSHOUL`, `04LJOU`, `05LZEN`, `07RSHOUL`, `08RJOU`, `09RZEN`, `11HIP2_T`, `11HIP_TC`, `11HOLDER`, `12LMOMO`, `13LSUNE`, `14LFOOT`, `15RMOMO`, `16RSUNE`, `17RFOOT`
- Pais (18 ossos): 0→-1 1→0 2→1 3→1 4→3 5→4 6→5 7→1 8→7 9→8 10→9 11→0 12→11 13→12 14→13 15→11 16→15 17→16
- Materiais: `MSB`

### LockerDeadBody — `CHARA/DEAD.ILM` + `ANIM/DEAD.ANM`

- Partes (6): `01CHEST_`, `02PIPE_T`, `03HEAD`, `04RHAND`, `05LHAND`, `06HIP`
- Pais (7 ossos): 0→-1 1→0 2→0 3→1 4→1 5→1 6→2
- Materiais: `DEAD`

### Cybil — `CHARA/SIBYL.ILM` + `ANIM/SBL.ANM`

- Partes (22): `01CHEST_`, `02HEAD1`, `02NECK`, `03LSHOUL`, `04LJOU`, `05LZEN`, `07RSHOUL`, `08RJOU`, `09RZEN`, `11HIP2_T`, `11HIP_TC`, `11HOLDER`, `12LMOMO`, `13LSUNE`, `14LFOOT`, `15RMOMO`, `16RSUNE`, `17RFOOT`, `06LHAND`, `06LGUN`, `10RHAND`, `10RGUN`
- Pais (18 ossos): 0→-1 1→0 2→1 3→1 4→3 5→4 6→5 7→1 8→7 9→8 10→9 11→0 12→11 13→12 14→13 15→11 16→15 17→16
- Materiais: `SIBYL`

### EndingCybil — `CHARA/SIBYL.ILM` + `ANIM/SBL2.ANM`

- Partes (22): `01CHEST_`, `02HEAD1`, `02NECK`, `03LSHOUL`, `04LJOU`, `05LZEN`, `07RSHOUL`, `08RJOU`, `09RZEN`, `11HIP2_T`, `11HIP_TC`, `11HOLDER`, `12LMOMO`, `13LSUNE`, `14LFOOT`, `15RMOMO`, `16RSUNE`, `17RFOOT`, `06LHAND`, `06LGUN`, `10RHAND`, `10RGUN`
- Pais (18 ossos): 0→-1 1→0 2→1 3→1 4→3 5→4 6→5 7→1 8→7 9→8 10→9 11→0 12→11 13→12 14→13 15→11 16→15 17→16
- Materiais: `SIBYL`

### Cheryl — `CHARA/SRL.ILM` + `ANIM/SRL.ANM`

- Partes (20): `01CHEST2`, `01CHEST_`, `02HEAD1`, `02NECK`, `03LSHOUL`, `04LJOU`, `05LZEN`, `06LHAND`, `07RSHOUL`, `08RJOU`, `09RZEN`, `10RHAND`, `11HIP2_T`, `11HIP_TC`, `12LMOMO`, `13LSUNE`, `14LFOOT`, `15RMOMO`, `16RSUNE`, `17RFOOT`
- Pais (18 ossos): 0→-1 1→0 2→1 3→1 4→3 5→4 6→5 7→1 8→7 9→8 10→9 11→0 12→11 13→12 14→13 15→11 16→15 17→16
- Materiais: `SRL`

### Cat — `CHARA/CAT.ILM` + `ANIM/CAT.ANM`

- Partes (19): `01BODY_T`, `02FRLEG1`, `03FRLEG2`, `04FRLEG3`, `05FLLEG1`, `06FLLEG2`, `07FLLEG3`, `08NECK`, `08NECK2`, `09HEAD`, `10HIP_TC`, `11BRLEG1`, `12BRLEG2`, `13BRLEG3`, `14BLLEG1`, `15BLLEG2`, `16BLLEG3`, `17TAIL1`, `18TAIL2`
- Pais (19 ossos): 0→-1 1→0 2→1 3→2 4→3 5→1 6→5 7→6 8→1 9→8 10→0 11→10 12→11 13→12 14→10 15→14 16→15 17→10 18→17
- Materiais: `CAT`

### Dahlia — `CHARA/DARIA.ILM` + `ANIM/DA.ANM`

- Partes (22): `10RHAND`, `10RHAND2`, `10RKEY`, `10FLAURO`, `01CHEST_`, `02HEAD1`, `02NECK`, `03LSHOUL`, `04LJOU`, `05LZEN`, `06LHAND`, `07RSHOUL`, `08RJOU`, `09RZEN`, `11HIP2_T`, `11HIP_TC`, `12LMOMO`, `13LSUNE`, `14LFOOT`, `15RMOMO`, `16RSUNE`, `17RFOOT`
- Pais (18 ossos): 0→-1 1→0 2→1 3→1 4→3 5→4 6→5 7→1 8→7 9→8 10→9 11→0 12→11 13→12 14→13 15→11 16→15 17→16
- Materiais: `DARIA`

### EndingDahlia — `CHARA/DARIA.ILM` + `ANIM/DA2.ANM`

- Partes (22): `10RHAND`, `10RHAND2`, `10RKEY`, `10FLAURO`, `01CHEST_`, `02HEAD1`, `02NECK`, `03LSHOUL`, `04LJOU`, `05LZEN`, `06LHAND`, `07RSHOUL`, `08RJOU`, `09RZEN`, `11HIP2_T`, `11HIP_TC`, `12LMOMO`, `13LSUNE`, `14LFOOT`, `15RMOMO`, `16RSUNE`, `17RFOOT`
- Pais (18 ossos): 0→-1 1→0 2→1 3→1 4→3 5→4 6→5 7→1 8→7 9→8 10→9 11→0 12→11 13→12 14→13 15→11 16→15 17→16
- Materiais: `DARIA`

### Lisa — `CHARA/LISA.ILM` + `ANIM/LS.ANM`

- Partes (23): `01CHEST2`, `01CHEST_`, `02HEAD1`, `02NECK`, `03LSHOUL`, `04LJOU`, `05LZEN`, `06LHAND`, `07RSHOUL`, `08RJOU`, `09RZEN`, `10RHAND`, `11HIP2_T`, `11HIP_TC`, `12LMOMO`, `13LSUNE`, `14LFOOT`, `15RMOMO`, `16RSUNE`, `17RFOOT`, `18HAIR1`, `19HAIR2`, `20HAIR3`
- Pais (21 ossos): 0→-1 1→0 2→1 3→1 4→3 5→4 6→5 7→1 8→7 9→8 10→9 11→0 12→11 13→12 14→13 15→11 16→15 17→16 18→2 19→2 20→19
- Materiais: `LISA`

### BloodyLisa — `CHARA/BLISA.ILM` + `ANIM/BLS.ANM`

- Partes (23): `01CHEST2`, `01CHEST_`, `02HEAD1`, `02NECK`, `03LSHOUL`, `04LJOU`, `05LZEN`, `06LHAND`, `07RSHOUL`, `08RJOU`, `09RZEN`, `10RHAND`, `11HIP2_T`, `11HIP_TC`, `12LMOMO`, `13LSUNE`, `14LFOOT`, `15RMOMO`, `16RSUNE`, `17RFOOT`, `18HAIR1`, `19HAIR2`, `20HAIR3`
- Pais (21 ossos): 0→-1 1→0 2→1 3→1 4→3 5→4 6→5 7→1 8→7 9→8 10→9 11→0 12→11 13→12 14→13 15→11 16→15 17→16 18→2 19→2 20→19
- Materiais: `BLISA`

### Alessa — `CHARA/AR.ILM` + `ANIM/AR.ANM`

- Partes (21): `01CHEST2`, `01CHEST_`, `02HEAD1`, `02NECK`, `03LSHOUL`, `04LJOU`, `05LZEN`, `06LHAND`, `07RSHOUL`, `08RJOU`, `09RZEN`, `10RHAND`, `11HIP_TC`, `12LMOMO`, `13LSUNE`, `14LFOOT`, `15RMOMO`, `16RSUNE`, `17RFOOT`, `18HAIR1_`, `19HAIR2_`
- Pais (20 ossos): 0→-1 1→0 2→1 3→1 4→3 5→4 6→5 7→1 8→7 9→8 10→9 11→0 12→11 13→12 14→13 15→11 16→15 17→16 18→2 19→18
- Materiais: `AR`

### GhostChildAlessa — `CHARA/TAR.ILM` + `ANIM/TAR.ANM`

- Partes (19): `01CHEST2`, `01CHEST_`, `02HEAD1`, `02NECK`, `03LSHOUL`, `04LJOU`, `05LZEN`, `06LHAND`, `07RSHOUL`, `08RJOU`, `09RZEN`, `10RHAND`, `11HIP_TC`, `12LMOMO`, `13LSUNE`, `14LFOOT`, `15RMOMO`, `16RSUNE`, `17RFOOT`
- Pais (18 ossos): 0→-1 1→0 2→1 3→1 4→3 5→4 6→5 7→1 8→7 9→8 10→9 11→0 12→11 13→12 14→13 15→11 16→15 17→16
- Materiais: `TAR`

### BloodyIncubator — `CHARA/BAR.ILM` + `ANIM/BAR.ANM`

- Partes (25): `01CHEST2`, `01CHEST_`, `02HEAD1`, `02NECK`, `03LSHOUL`, `04LJOU`, `05LZEN`, `06LHAND`, `07RSHOUL`, `08RJOU`, `09RZEN`, `10RHAND`, `11HIP_TC`, `12LMOMO`, `13LSUNE`, `14LFOOT`, `15RMOMO`, `16RSUNE`, `17RFOOT`, `18HAIR1`, `19HAIR2`, `20LSODE1`, `21LSODE2`, `22RSODE1`, `23RSODE2`
- Pais (24 ossos): 0→-1 1→0 2→1 3→1 4→3 5→4 6→5 7→1 8→7 9→8 10→9 11→0 12→11 13→12 14→13 15→11 16→15 17→16 18→2 19→18 20→5 21→20 22→9 23→22
- Materiais: `BAR`

### Kaufmann — `CHARA/KAU.ILM` + `ANIM/KAU.ANM`

- Partes (23): `06LHAND`, `06LHAND2`, `06LBAG`, `10RHAND_`, `10RHAND2`, `10RGUN`, `10RAGLA`, `01CHEST_`, `02HEAD1`, `02NECK`, `03LSHOUL`, `04LJOU`, `05LZEN`, `07RSHOUL`, `08RJOU`, `09RZEN`, `11HIP_TC`, `12LMOMO`, `13LSUNE`, `14LFOOT`, `15RMOMO`, `16RSUNE`, `17RFOOT`
- Pais (18 ossos): 0→-1 1→0 2→1 3→1 4→3 5→4 6→5 7→1 8→7 9→8 10→9 11→0 12→11 13→12 14→13 15→11 16→15 17→16
- Materiais: `KAU`

### EndingKaufmann — `CHARA/KAU.ILM` + `ANIM/KAU2.ANM`

- Partes (23): `06LHAND`, `06LHAND2`, `06LBAG`, `10RHAND_`, `10RHAND2`, `10RGUN`, `10RAGLA`, `01CHEST_`, `02HEAD1`, `02NECK`, `03LSHOUL`, `04LJOU`, `05LZEN`, `07RSHOUL`, `08RJOU`, `09RZEN`, `11HIP_TC`, `12LMOMO`, `13LSUNE`, `14LFOOT`, `15RMOMO`, `16RSUNE`, `17RFOOT`
- Pais (18 ossos): 0→-1 1→0 2→1 3→1 4→3 5→4 6→5 7→1 8→7 9→8 10→9 11→0 12→11 13→12 14→13 15→11 16→15 17→16
- Materiais: `KAU`

### Flauros — `CHARA/BFLU.ILM` + `ANIM/BFLU.ANM`

- Partes (10): `01BFLAU`, `02BOX1`, `03BOX2`, `04BOX3`, `05BOX4`, `06LIGHT1`, `07LIGHT2`, `08LIGHT3`, `09LIGHT4`, `10LIGHT5`
- Pais (11 ossos): 0→-1 1→0 2→1 3→1 4→1 5→1 6→1 7→1 8→1 9→1 10→1
- Materiais: `BFLU`

### LittleIncubus — `CHARA/LITL.ILM` + `ANIM/LITL.ANM`

- Partes (10): `01CHEST`, `02HEAD`, `03LARM1`, `04LARM2`, `05RARM1`, `06RARM2`, `07WING1`, `08RWING`, `09LWING`, `10BODY_T`
- Pais (11 ossos): 0→-1 1→10 2→1 3→1 4→3 5→1 6→5 7→1 8→7 9→7 10→0
- Materiais: `LITL`

### GhostDoctor — `CHARA/DOC.ILM` + `ANIM/DOC.ANM`

- Partes (18): `01CHEST_`, `02HEAD1`, `02NECK`, `03LSHOUL`, `04LJOU`, `05LZEN`, `06LHAND`, `07RSHOUL`, `08RJOU`, `09RZEN`, `10RHAND`, `11HIP_TC`, `12LMOMO`, `13LSUNE`, `14LFOOT`, `15RMOMO`, `16RSUNE`, `17RFOOT`
- Pais (18 ossos): 0→-1 1→0 2→1 3→1 4→3 5→4 6→5 7→1 8→7 9→8 10→9 11→0 12→11 13→12 14→13 15→11 16→15 17→16
- Materiais: `DOC`

### Parasite — `CHARA/ICU.ILM` + `ANIM/ICU.ANM`

- Partes (7): `01BODY_T`, `02HEAD`, `03TAIL1`, `04TAIL`, `05TAIL`, `06LHAND`, `07RHAND`
- Pais (8 ossos): 0→-1 1→0 2→1 3→0 4→3 5→4 6→1 7→1
- Materiais: `ICU`

## Tabelas de animação no código

Entradas `s_AnimInfo` por tabela em `src/maps/characters` e `src/maps/chara_global` (cada animação costuma ter 2 entradas: transição + reprodução). Os demais personagens montam as tabelas no overlay do mapa.

- `AIR_SCREAMER_ANIM_INFOS`: 56 entradas
