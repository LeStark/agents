"""Build traceable, non-aggregated evidence tables for Einstein manuscripts.

Input: a frozen revision.json and a table specification.  Output: an editable
Einstein table block plus per-cell provenance.  No claims of scientific truth,
no conversion or statistical aggregation, and no external services.
"""
import argparse
from copy import deepcopy
from hashlib import sha256
import json
import math
from pathlib import Path


FIELDS = {
    'id': 'ID resultado', 'estudio': 'ID estudio', 'publicacion': 'Publicación',
    'tema': 'Tema', 'desenlace': 'Desenlace', 'contexto': 'Contexto',
    'resultado': 'Resultado', 'unidad': 'Unidad', 'comparador': 'Comparador',
    'limitacion': 'Limitación', 'calidad': 'Calidad', 'localizador': 'Localizador',
}
MISSING = {'NR': 'No reportado', 'NV': 'No verificable',
           'N/A': 'No aplica', 'NA': 'No aplica'}


def digest(data):
    return sha256(json.dumps(data, sort_keys=True, ensure_ascii=False,
                             allow_nan=False).encode('utf-8')).hexdigest()


def check(ok, message):
    if not ok:
        raise ValueError(message)


def _text(value, message):
    check(isinstance(value, str) and bool(value.strip()), message)
    return value.strip()


def _display(value):
    if value is None:
        return 'No reportado'
    check(isinstance(value, (str, int, float)) and not isinstance(value, bool),
          'La celda debe ser texto o un número finito.')
    check(not isinstance(value, float) or math.isfinite(value), 'Valor no finito.')
    s = str(value).strip()
    return MISSING.get(s.upper(), s) if s else 'No reportado'


def build_table(revision, spec):
    """Return the editable V5 element and a reproducibility/provenance ledger.

    The same study may appear in several publications: rows are *results*, not
    independent studies. Source IDs, units and locator are explicit by default
    and never inferred from another study. A blank is not interpreted as zero.
    """
    check(isinstance(revision, dict) and isinstance(spec, dict), 'Se requieren objetos JSON.')
    check(set(spec) == {'ids', 'fields', 'referencia', 'titulo'}, 'Campos de especificación inválidos.')
    ids, fields = spec['ids'], spec['fields']
    check(isinstance(ids, list) and 0 < len(ids) <= 199 and
          all(isinstance(i, str) and i.strip() for i in ids) and
          len(ids) == len(set(ids)), 'IDs de resultados inválidos o repetidos.')
    check(isinstance(fields, list) and 0 < len(fields) <= 20 and
          all(isinstance(f, str) and f in FIELDS for f in fields) and
          len(fields) == len(set(fields)), 'Campos de tabla inválidos o repetidos.')
    check({'id', 'publicacion', 'estudio', 'unidad', 'localizador'} <= set(fields),
          'Las columnas id, publicacion, estudio, unidad y localizador son obligatorias.')
    label = _text(spec['referencia'], 'Falta referencia de tabla.')
    title = _text(spec['titulo'], 'Falta título de tabla.')
    check(len(label) <= 100 and len(title) <= 300, 'Título o referencia demasiado largos.')
    rows = revision.get('resultados')
    sources = revision.get('fuentes')
    check(isinstance(rows, list) and isinstance(sources, dict), 'Matriz de evidencia inválida.')
    indexed = {}
    for position, row in enumerate(rows):
        check(isinstance(row, dict) and isinstance(row.get('id'), str), 'Resultado inválido.')
        rid = row['id']
        check(rid not in indexed, 'ID de resultado duplicado: ' + rid)
        indexed[rid] = (position, row)
    check(set(ids) <= set(indexed), 'La tabla contiene IDs de evidencia desconocidos.')
    publications = set()
    cells = []
    body = [[FIELDS[f] for f in fields]]
    for row_number, rid in enumerate(ids, 1):
        index, result = indexed[rid]
        pub = _text(result.get('publicacion'), 'Falta publicación para ' + rid)
        study = _text(result.get('estudio'), 'Falta estudio para ' + rid)
        check(pub in sources, 'Publicación no registrada: ' + pub)
        publications.add(pub)
        rendered = []
        for column_number, field in enumerate(fields):
            rendered.append(_display(result.get(field)))
            cells.append({'fila': row_number, 'columna': column_number,
                          'resultado_id': rid, 'estudio_id': study, 'publicacion_id': pub,
                          'campo': field, 'origen': f'/resultados/{index}/{field}',
                          'valor': rendered[-1], 'ausente': field not in result or result[field] is None})
        body.append(rendered)
    source_label = '; '.join(sorted(publications))
    visual = {'tipo': 'tabla', 'ids': list(ids), 'referencia': label, 'fuente': source_label,
              'titulo': f'{label}. {title}. Fuente: {source_label}', 'filas': body}
    ledger = {'revision_sha256': digest(revision), 'spec_sha256': digest(spec),
              'elemento_sha256': digest(visual), 'ids': list(ids), 'fields': list(fields),
              'celdas': cells, 'simulado': bool(revision.get('simulado')),
              'limitaciones': ['Cada fila representa un resultado, no necesariamente un estudio independiente.',
                               'No se realizaron conversiones, agrupaciones ni validación científica de la fuente.']}
    return {'elemento': visual, 'procedencia': ledger}


def verify_table(revision, spec, artifact):
    check(artifact == build_table(revision, spec), 'La tabla o su procedencia han cambiado.')
    return True



def attach_table(revision, spec):
    """Attach immutable provenance to an editable manuscript table element."""
    artifact = build_table(revision, spec)
    return {**deepcopy(artifact['elemento']),
            'scientific': {'spec': deepcopy(spec),
                           'procedencia': deepcopy(artifact['procedencia'])}}


def verify_embedded(revision, element):
    """Reconstruct all table cells and lineage, never trust author-supplied values."""
    check(isinstance(element, dict), 'Elemento de tabla inválido.')
    proof = element.get('scientific')
    check(isinstance(proof, dict) and set(proof) == {'spec', 'procedencia'},
          'Falta la procedencia estructurada de la tabla.')
    return verify_table(revision, proof['spec'],
                        {'elemento': {k: v for k, v in element.items() if k != 'scientific'},
                         'procedencia': proof['procedencia']})

def _read(path):
    def unique(pairs):
        out = {}
        for key, val in pairs:
            check(key not in out, 'Clave JSON duplicada: ' + key)
            out[key] = val
        return out
    return json.loads(Path(path).read_text('utf-8-sig'), object_pairs_hook=unique,
                      parse_constant=lambda x: (_ for _ in ()).throw(ValueError('Número no finito.')))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('revision', type=Path)
    parser.add_argument('spec', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--embedded', action='store_true', help='Generar bloque listo para el manuscrito con procedencia.')
    args = parser.parse_args()
    try:
        revision, spec = _read(args.revision), _read(args.spec)
        result = attach_table(revision, spec) if args.embedded else build_table(revision, spec)
        with args.output.open('x', encoding='utf-8') as output:
            json.dump(result, output, ensure_ascii=False, indent=2, allow_nan=False)
            output.write('\n')
    except (ValueError, TypeError, KeyError, OSError) as exc:
        parser.error(str(exc))


if __name__ == '__main__':
    main()
