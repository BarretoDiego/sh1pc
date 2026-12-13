"""Write the item evidence table and the hash-locked installation manifest."""
import argparse
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from catalog import HERE, QA, entries
from validate import inspect


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--reviewed', action='store_true', help='assert that every current contact sheet was visually inspected')
    args = parser.parse_args()
    names = {}
    for _, name, _, filename in entries():
        names.setdefault(filename, []).append(name)
    names['MAP_HIDE'] = ['Paper map']
    rows = []
    manifest = {}
    total = 0
    for filename in sorted(names):
        stem = f'{filename}.glb'
        path = QA/'staging'/stem
        metrics = inspect(path)
        renders = [QA/'renders'/f'{filename}-{view}.png' for view in (1, 2)]
        if not all(render.exists() for render in renders):
            raise FileNotFoundError(f'{filename}: missing render evidence')
        status = 'Validado no Blender; 2 vistas revisadas' if args.reviewed else 'Validado no Blender; revisão visual pendente'
        evidence = '; '.join(str(render.relative_to(HERE.parents[2])) for render in renders)
        rows.append(f"| {' / '.join(names[filename])} | `{stem}` | {metrics['triangles']} | {metrics['vertices']} | {status} | {evidence} |")
        manifest[filename] = hashlib.sha256(path.read_bytes()).hexdigest()
        total += metrics['triangles']
    text = '\n'.join([
        '# Relatório de itens', '',
        f"Modelos únicos: **{len(rows)}** (inclui `MAP_HIDE`). Triângulos: **{total:,}** no total; máximo por item: **{max(inspect(QA/'staging'/f'{name}.glb')['triangles'] for name in names):,}**.", '',
        'Cada GLB foi reaberto pelo Blender após a exportação. A validação audita estrutura de um nó/uma malha/uma primitiva, PNG embutido, índices, triângulos, normais, UVs e áreas degeneradas. As folhas em `pc_port/build/gamedata/itemgen-qa/sheets/` reúnem as duas vistas usadas na revisão visual.', '',
        '| Item | Arquivo | Tris | Vértices | Status | Evidência |',
        '|---|---|---:|---:|---|---|',
        *rows, '',
        '## Instalação', '',
        'Os GLBs finais ficam em `pc_port/build/gamedata/load/ITEM/`. O arquivo `pc_port/build/gamedata/itemgen-qa/reviewed.json` prende a instalação aos hashes revisados; `review.py --install <manifesto>` preserva qualquer destino anterior em `itemgen-qa/backups/`.', '',
        '## Limitações', '',
        '- A validação visual usa duas vistas de estúdio por item, não uma animação contínua.',
        '- A aparência dentro do jogo depende do binário e dos shaders do port; a evidência Blender não substitui o teste no motor.',
        '- `UNQ40` requer o mapeamento específico da Lobby key descrito em `ITEMS.md`; `UNQ4D` é compartilhado pelas duas chaves de esgoto.',
    ])+'\n'
    (HERE/'REPORT.md').write_text(text)
    (QA/'reviewed.json').write_text(json.dumps(manifest, indent=2, sort_keys=True)+'\n')
    print(f'{len(rows)} models, {total} triangles; reviewed={args.reviewed}')


if __name__ == '__main__':
    main()
