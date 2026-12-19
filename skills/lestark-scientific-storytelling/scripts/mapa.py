"""Freeze the evidence and group reports and claims without pooling outcomes."""
import argparse
from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path
import re


def check(ok, message):
    if not ok:
        raise ValueError(message)


def text(row, key):
    value = row.get(key)
    check(isinstance(value, str) and value.strip(), 'Falta texto en ' + key)
    return value.strip()


def digest(data):
    return sha256(json.dumps(data, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def screening(data):
    rows = data.get('cribado', [])
    count = data.get('pendientes')
    check(count is None or type(count) is int and count >= 0,
          'pendientes debe ser un entero no negativo.')
    check(isinstance(rows, list), 'cribado debe ser una lista.')
    observed = sum(bool(re.search(r'pendiente|sin decisi[oó]n|pending|incomplet',
                                  str(r.get('estado', '')), re.I)) for r in rows)
    if count is not None and count < observed:
        raise ValueError('El total pendiente contradice el cribado.')
    status = 'incompleto' if count or observed else ('cerrado declarado' if count == 0 else 'desconocido')
    return {'estado': status, 'pendientes': count, 'filas_pendientes': observed}


def build(data):
    sources = data['fuentes']
    check(isinstance(sources, dict), 'fuentes debe ser un objeto.')
    rows, groups = {}, defaultdict(list)
    publications, doi = defaultdict(set), defaultdict(list)
    for pid, src in sources.items():
        for key in ('autores', 'titulo', 'anio', 'referencia'):
            text(src, key)
        key = re.sub(r'^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)', '',
                     str(src.get('doi') or src.get('url', '')).strip().lower())
        if key.startswith('10.'):
            doi[key].append(pid)
    for row in data['resultados']:
        for key in ('id', 'estudio', 'publicacion', 'tema', 'desenlace', 'contexto',
                    'resultado', 'limitacion', 'calidad', 'localizador'):
            text(row, key)
        rid, pid = row['id'], row['publicacion']
        check(rid not in rows, 'Resultado duplicado: ' + rid)
        check(pid in sources, 'Fuente ausente: ' + pid)
        rows[rid] = row
        groups[row['tema'], row['desenlace']].append(rid)
        publications[row['estudio']].add(pid)
    check(rows, 'Sin evidencia extraída. Documenta el resultado vacío y sus límites.')
    outline = []
    for s in data['secciones']:
        ids = s['ids']
        check(isinstance(ids, list) and set(ids) <= rows.keys(), 'Sección con ID sin evidencia.')
        outline.append({'titulo': text(s, 'titulo'), 'texto': text(s, 'texto'), 'ids': ids,
                        'comparador': s.get('comparador'), 'objecion': s.get('objecion'),
                        'limites': sorted({rows[k]['limitacion'] for k in ids})})
    topics = []
    for (topic, outcome), ids in sorted(groups.items()):
        studies = sorted({rows[i]['estudio'] for i in ids})
        topics.append({'tema': topic, 'desenlace': outcome, 'ids': ids, 'estudios': studies,
                       'contextos': sorted({rows[i]['contexto'] for i in ids}),
                       'unidades': sorted({rows[i].get('unidad') or 'NV' for i in ids})})
    return {'version': 1, 'revision_sha256': digest(data), 'simulado': bool(data.get('simulado')),
            'titulo': text(data, 'titulo'), 'pregunta': text(data, 'pregunta'),
            'alcance': text(data, 'alcance'), 'tesis': data.get('tesis'),
            'cribado': screening(data), 'temas': topics, 'apartados': outline,
            'n_estudios': len(publications), 'n_publicaciones': len(sources),
            'solapes': {k: sorted(v) for k, v in publications.items() if len(v) > 1},
            'doi_repetidos': {k: v for k, v in doi.items() if len(v) > 1},
            'relaciones': data.get('relaciones', []), 'resultados': rows, 'fuentes': sources}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('revision', type=Path)
    parser.add_argument('salida', type=Path)
    args = parser.parse_args()
    try:
        result = build(json.loads(args.revision.read_text('utf-8-sig')))
        with args.salida.open('x', encoding='utf-8') as out:
            json.dump(result, out, ensure_ascii=False, indent=2)
    except (ValueError, KeyError, TypeError, AttributeError, OSError) as exc:
        parser.error(str(exc))
