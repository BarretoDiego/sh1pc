# QA — tour dos mapas

`tour.py` sobe o jogo num sandbox para cada mapa (`map = mapX_sYY` no config do sandbox), simula o pad com `PSYX_PAD_AT`, captura prints **só da janela do processo lançado** (CGWindowID filtrado por PID + `screencapture -l`), lê o log e mede fps, `[WORLDMESH]`, erros e RSS. Gera `results.json`, `report.md` e contact sheets por grupo (`map0`…`map7`).

Só macOS. Precisa de `python3` com Pillow (o `python3` do mise tem) e `swiftc` (compila `winlist.swift` uma vez em `build/gamedata/qa/.bin/`). Permissão de Gravação de Tela para o terminal/T3 Code.

## Uso

```
cd pc_port
python3 tools/qa/tour.py run                                   # 43 mapas, ~75 s cada (~1 h), build/SilentHillPC
python3 tools/qa/tour.py run --binary build-luz/SilentHillPC --label luz   # contra o build de outro agente
python3 tools/qa/tour.py run --maps map2_s00,map5_s01 --secs 60            # alguns mapas
python3 tools/qa/tour.py run --maps map2                                   # grupo inteiro
python3 tools/qa/tour.py run --resume --out <pasta>                        # continua uma rodada interrompida
python3 tools/qa/tour.py soak --maps map2_s00,map2_s02,map4_s06 --secs 120 # memória/trechos residentes (seção 10)
python3 tools/qa/tour.py sheets --out <pasta>                              # refaz contact sheets
python3 tools/qa/tour.py report --out <pasta>                              # refaz report.md
```

Cada mapa dura `--secs` + ~3 s; o tour completo (43 mapas) leva ~55 min. Rode um jogo por vez: o script já não abre dois, mas outros agentes rodando o jogo derrubam o fps (coluna "outros jogos").

Opções úteis: `--binary` (qualquer build; recursos que faltarem no diretório do binário vêm de `pc_port/build`), `--config` (config-base; padrão é o `config.cfg` do diretório do binário), `--set chave=valor` (sobrescreve chave só no sandbox, repetível), `--shots 4` / `--shots-at 20,40,60`, `--profile walk|run|boot|none` (`run` segura Quadrado para correr; é o padrão do `soak`), `--pad-spec "6-6.25:8,..."` (PSYX_PAD_AT literal), `--label`, `--out`.

Saída padrão: `pc_port/build/gamedata/qa/tour/<data>_<label>/<mapa>/{shotN_tS.png, SilentHill_*.log, result.json}`, mais `results.json`, `report.md`, `sheets/sheet_mapN.jpg`.

## O que ele faz e o que não faz

- Nunca compila, nunca mexe em `pc_port/build/config.cfg` (copia para `pc_port/build/qa-tour-<label>/config.cfg`), nunca mata processo que não seja o que ele lançou, nunca roda dois jogos ao mesmo tempo. Se outro agente estiver rodando o jogo, o fps cai: a coluna "outros jogos" do relatório mostra quantos `SilentHillPC` de terceiros ele viu durante o mapa.
- Entrada do pad (perfil `walk`): pares **Start** (pula a cena em tempo real; onde não há cena abre o pause) + **X** 1,2 s depois (fecha o pause / avança legenda) em 6, 10, 14 e 18 s; X a cada 2,5 s até 24 s; depois **cima** em trechos de 7 s com curvas alternadas. Os prints saem em ~20 s (chegada), ~36, ~53 e ~70 s.
- Máscaras do `PSYX_PAD_AT` são os bits do pad PSX: `0010` cima, `0020` direita, `0040` baixo, `0080` esquerda, `4000` X, `2000` círculo, **`1000` triângulo (= abre o MAPA, não é "cima")**, `8000` quadrado, `0008` Start, `0001` Select.
- A coluna "cobertura tex." lê `pc_port/tools/texgen/coverage.json` (por chunk) e pondera pelos chunks GLB que o log mostra decodificados no mapa; marca "GLB novo, print antigo" se o GLB foi regenerado depois da execução. Sem o arquivo fica ⬜.
- Memória: o `soak` usa `footprint -p` (memória física real). O RSS do macOS despenca sob pressão de memória e não serve para achar vazamento. A tendência é calculada depois de `--warmup 60` s.
- FMV: cenas com FMV bloqueiam um quadro por 13–17 s; o relatório usa o pior quadro fora da primeira janela de 1 s de log e marca "ok (tocou FMV)".
- Status automáticos: `ok`, `saiu cedo (rc=…)` (crash), `sem janela`, `sem quadros no log`, `ok (print preto/uniforme)`. O julgamento visual (pixelização, serrilhado, textura errada, buraco, z-fighting, câmera) é manual, lendo `sheets/` e os `shotN`.
- O jogo usa o `control_style` do config-base. O config atual do usuário tem `control_style = ots` (câmera por cima do ombro); para ver a câmera original fixa use `--set control_style=classic`.
