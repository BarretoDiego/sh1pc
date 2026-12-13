"""Resolve the English names and the actual item-to-file mapping from the checkout."""
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
DATA = ROOT / 'pc_port/build/gamedata'
QA = DATA / 'itemgen-qa'
CATEGORY = ['','Saúde','Chaves','Quebra-cabeças','Armas brancas e ferramentas','Armas de fogo','Munição','Equipamento']


def entries():
    header = (ROOT/'include/bodyprog/items.h').read_text().split('typedef enum _InvItemId')[1].split('}')[0]
    names = (ROOT/'src/bodyprog/items/item_screens_3.c').read_text().split('"Health_drink(s)"',1)[1].split('#endif')[0]
    labels = ['Health drink'] + [v.strip('"').replace('_',' ').replace('(s)','') for v in re.findall(r'"[^"]*"|NULL',names)]
    dispatch = (ROOT/'pc_port/src/pc_item_unq.c').read_text()
    bindings = dict(re.findall(r'\{ InvItemId_(\w+)\s*, FILE_ITEM_(UNQ\w\w)_TMD',dispatch))
    for symbol, i in re.findall(r'InvItemId_(\w+)\s*=\s*(\d+)',header):
        i = int(i)
        if i < 32 or symbol.startswith('Cutscene'): continue
        file = bindings.get(symbol,{'FirstAidKit':'UNQ20','LobbyKey':'UNQ40'}.get(symbol))
        if not file: raise ValueError(symbol)
        yield i, labels[i-32], CATEGORY[i//32], file


def write_catalog():
    lines = ['# Catálogo de itens', '', 'IDs do enum em `include/bodyprog/items.h`, nomes da tela em inglês e destinos de `pc_item_unq.c`. O jogo usa duas chaves de esgoto com o mesmo arquivo. A chave do lobby tem a ressalva abaixo.', '', '| ID decimal | ID hex | Nome na tela | Grupo | Arquivo |','|---:|---:|---|---|---|']
    for i,name,group,file in entries():
        lines.append(f'| {i} | 0x{i:02X} | {name} | {group} | {file}.glb |')
    lines += ['','## Rotas especiais','','- O kit (ID 33) usa o fallback UNQ20. A chave do lobby (64) também cai nesse fallback na tabela PC e no switch do jogo. UNQ40 existe no disco e exibe uma chave. Seu GLB é preparado para a chave do lobby e requer mapeamento específico no motor.',
              '- O mapa é uma aquisição por flags (`Event_PaperMapTake` e evento do café) com imagem TIM própria por área. O modelo compartilhado de pickup usa `MAP_HIDE.glb`. A tela do mapa continua lendo o TIM.',
              '- IDs 164–169 são objetos de cutscene. Empty e Unequipped são sentinelas. Nenhum deles possui um coletável independente nesse catálogo.',
              '- O enum contém Camera, Flauros, Unknown liquid, Amulet of Solomon e Crest of Mercury. Não fornece IDs independentes para “Camera of the Sun” e “Halo of the Sun”.']
    (HERE/'ITEMS.md').write_text('\n'.join(lines)+'\n')

if __name__ == '__main__':
    write_catalog()
