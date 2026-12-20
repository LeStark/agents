"""Render a local, evidence-linked study coverage diagram; no AI or network."""
import argparse
from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path


def create(revision, ids, output, title):
    from PIL import Image, ImageDraw, ImageFont
    if not isinstance(ids, list) or not ids or len(ids) != len(set(ids)):
        raise ValueError('Provide distinct result IDs.')
    rows = {r['id']: r for r in revision['resultados']}
    if set(ids) - rows.keys():
        raise ValueError('Unknown evidence ID.')
    groups = defaultdict(set)
    for rid in ids:
        groups[rows[rid]['tema']].add(rows[rid]['estudio'])
    if len(groups) > 12 or any(len(k) > 80 for k in groups):
        raise ValueError('Too many categories or labels.')
    if not isinstance(title, str) or not title.strip() or len(title) > 100:
        raise ValueError('Diagram title required (max 100 characters).')
    output = Path(output)
    if output.suffix.lower() != '.png' or output.exists() or output.is_symlink():
        raise ValueError('Use a new PNG file.')
    try:
        font = ImageFont.truetype('DejaVuSans.ttf', 18)
        bold = ImageFont.truetype('DejaVuSans-Bold.ttf', 22)
    except OSError:
        font = ImageFont.load_default()
        bold = font
    im = Image.new('RGB', (1200, 150 + 76 * len(groups)), 'white')
    draw = ImageDraw.Draw(im)
    draw.text((25,20), title, fill='#172b3b', font=bold)
    draw.text((25,58), 'Estudios únicos por categoría; pueden aparecer en más de una categoría.', fill='#172b3b', font=font)
    max_count = max(len(v) for v in groups.values())
    for i, (label, studies) in enumerate(sorted(groups.items())):
        y = 105 + 76*i
        draw.text((25,y), label, fill='#172b3b', font=font)
        draw.rectangle((480,y,480 + 560*len(studies)/max_count,y+28), fill='#176b78')
        draw.text((1050,y), str(len(studies)), fill='#172b3b', font=font)
    if revision.get('simulado'):
        draw.text((25, im.height-30), 'DATOS SIMULADOS', fill='#8b0000', font=font)
    im.save(output, format='PNG')
    return {'archivo': output.name, 'sha256': sha256(output.read_bytes()).hexdigest(),
            'ids': ids, 'publicaciones': sorted({rows[i]['publicacion'] for i in ids})}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('revision', type=Path)
    p.add_argument('output', type=Path)
    p.add_argument('--ids', nargs='+', required=True)
    p.add_argument('--titulo', required=True)
    args = p.parse_args()
    try:
        print(json.dumps(create(json.loads(args.revision.read_text('utf-8-sig')),
                                args.ids,args.output,args.titulo),ensure_ascii=False))
    except (KeyError,ValueError,OSError,ImportError) as exc:
        p.error(str(exc))

if __name__ == '__main__':
    main()
