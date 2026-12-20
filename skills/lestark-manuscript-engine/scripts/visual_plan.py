"""Propose and validate an editable visual plan for one frozen evidence revision.

The plan describes what to create, not whether the evidence proves the prose.
No network, model calls or automatic quantitative synthesis are performed.
"""
import argparse
from copy import deepcopy
from hashlib import sha256
import importlib.util
import json
import re
from pathlib import Path


def digest(data):
    return sha256(json.dumps(data, sort_keys=True, ensure_ascii=False,
                             allow_nan=False).encode('utf-8')).hexdigest()


def check(condition, message):
    if not condition:
        raise ValueError(message)


def _planning():
    path = Path(__file__).absolute().with_name('planning.py')
    check(path.is_file() and not path.is_symlink(), 'Missing planning module.')
    spec = importlib.util.spec_from_file_location('_einstein_visual_planning', path)
    check(spec is not None and spec.loader is not None, 'Cannot load planning module.')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _figures():
    path = Path(__file__).absolute().with_name('scientific_figures.py')
    check(path.is_file() and not path.is_symlink(), 'Missing scientific figure generator.')
    spec = importlib.util.spec_from_file_location('_einstein_visual_figures', path)
    check(spec is not None and spec.loader is not None, 'Cannot load figure generator.')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _text(value, field, limit=500):
    check(isinstance(value, str) and bool(value.strip()) and len(value) <= limit,
          'Invalid ' + field)
    return value.strip()


def build_visual_plan(revision):
    """Draft a plan from section assignments; substantive choices require review."""
    original = _planning().build_plan(revision)
    entries = []
    for section in original['sections']:
        ids = section['evidence_ids']
        # Keep each table bounded even for an extensive literature review.
        for offset in range(0, len(ids), 100):
            chunk = ids[offset:offset+100]
            number = len(entries) + 1
            reference = 'Tabla ' + str(number)
            title = 'Evidencia: ' + section['title']
            entries.append({
                'id': f'T{number:03d}', 'section_id': section['section_id'],
                'role': 'tabla', 'state': 'propuesta',
                'purpose': 'Organizar los resultados seleccionados con sus fuentes y límites.',
                'spec': {'ids': list(chunk),
                         'fields': ['id', 'publicacion', 'estudio', 'resultado', 'unidad',
                                    'limitacion', 'localizador'],
                         'referencia': reference, 'titulo': title},
            })
    # A single descriptive overview, not a treatment-effect comparison.
    ordered_ids = next((list(s['evidence_ids']) for s in original['sections'] if s['evidence_ids']), [])
    coverage_warning = None
    if ordered_ids:
        index = {r['id']: r for r in revision['resultados']}
        publications = '; '.join(sorted({index[rid]['publicacion'] for rid in ordered_ids}))
        coverage = {'id': 'cobertura-temas', 'kind': 'coverage',
                    'title': 'Cobertura de estudios por tema', 'ids': ordered_ids,
                    'group_by': 'tema', 'referencia':'Figura 1',
                    'leyenda':'Figura 1. Cobertura de estudios por tema. Fuente: ' + publications}
        try:
            _figures().prepare(revision, coverage)
        except (ValueError, KeyError, TypeError) as exc:
            coverage_warning = 'Cobertura pendiente: ' + str(exc)
        else:
            entries.append({
                'id': 'F001', 'section_id': next(s['section_id'] for s in original['sections'] if s['evidence_ids']),
                'role': 'figura', 'state': 'propuesta',
                'purpose': 'Describir cobertura por tema; no interpretar como medida de efecto.',
                'spec': coverage,
            })
    prisma = {'status': 'pendiente',
              'reason': 'Requiere conteos conciliados y procedencia verificable; '
                        'no inferirlos desde resúmenes o registros parciales.'}
    if ordered_ids and revision.get('registros_prisma'):
        prisma_spec = {'id':'prisma', 'kind':'prisma', 'title':'Selección de estudios', 'ids':ordered_ids}
        try:
            _figures().prepare(revision, prisma_spec)
        except (ValueError, KeyError, TypeError):
            pass
        else:
            entries.append({'id':'F002',
                            'section_id':next(s['section_id'] for s in original['sections'] if s['evidence_ids']),
                            'role':'figura', 'state':'propuesta',
                            'purpose':'Mostrar el flujo de selección de registros conciliados.',
                            'spec':prisma_spec})
            prisma = {'status':'conciliado', 'reason':'Registro por fuente e identificador conciliado.'}
    return validate_visual_plan(revision, {
        'schema_version': 1, 'revision_sha256': digest(revision),
        'manuscript_plan_sha256': digest(original),
        'simulado': original['simulated'], 'entries': entries,
        'prisma': prisma,
        'limitations': ['Las propuestas requieren revisión científica y editorial.',
                        'La cobertura no representa efectos, calidad ni exhaustividad.']
                       + ([coverage_warning] if coverage_warning else []),
    })


def validate_visual_plan(revision, visual_plan):
    """Validate IDs, section scope and hashes; permits explicit, traceable edits."""
    original = _planning().build_plan(revision)
    check(isinstance(visual_plan, dict) and visual_plan.get('schema_version') == 1,
          'Invalid visual plan.')
    check(visual_plan.get('revision_sha256') == digest(revision) and
          visual_plan.get('manuscript_plan_sha256') == digest(original),
          'Visual plan belongs to another frozen revision or manuscript plan.')
    check(visual_plan.get('simulado') is original['simulated'], 'Invalid simulation marker.')
    entries = visual_plan.get('entries')
    check(isinstance(entries, list), 'Visual plan entries must be a list.')
    sections = {s['section_id']: s for s in original['sections']}
    all_ids = set(r['id'] for r in revision['resultados'])
    used = set()
    labels = set()
    figure_ids = set()
    for entry in entries:
        check(isinstance(entry, dict), 'Invalid visual plan entry.')
        ident = _text(entry.get('id'), 'visual ID', 80)
        check(re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,79}', ident) is not None, 'Unsafe visual ID.')
        check(ident not in used, 'Duplicate visual ID.')
        used.add(ident)
        section = entry.get('section_id')
        check(section in sections, 'Unknown manuscript section.')
        check(entry.get('role') in ('tabla', 'figura') and
              entry.get('state') in ('propuesta', 'aprobada', 'descartada'),
              'Invalid visual role or state.')
        _text(entry.get('purpose'), 'visual purpose')
        spec = entry.get('spec')
        check(isinstance(spec, dict), 'Visual spec must be an object.')
        ids = spec.get('ids')
        check(isinstance(ids, list) and ids and all(isinstance(x, str) and x in all_ids for x in ids)
              and len(ids) == len(set(ids)), 'Invalid or duplicate evidence IDs.')
        # Both tables and figures must be linked to the associated section.
        if entry['role'] == 'tabla':
            check(set(ids) <= set(sections[section]['evidence_ids']),
                  'Table IDs must belong to the selected section.')
            label = _text(spec.get('referencia'), 'table reference', 80).casefold()
            check(label not in labels, 'Duplicate table reference.')
            labels.add(label)
            _text(spec.get('titulo'), 'table title', 200)
            fields = spec.get('fields')
            check(isinstance(fields, list) and bool(fields) and
                  all(isinstance(v, str) and v for v in fields) and len(fields) == len(set(fields)),
                  'Table fields must be distinct names.')
            check({'id','publicacion','estudio','unidad','localizador'} <= set(fields), 'Missing required table columns.')
            path = Path(__file__).absolute().with_name('scientific_tables.py')
            check(path.is_file() and not path.is_symlink(), 'Missing scientific table generator.')
            loader = importlib.util.spec_from_file_location('_einstein_visual_tables', path)
            module = importlib.util.module_from_spec(loader)
            loader.loader.exec_module(module)
            module.build_table(revision, spec)
        else:
            check(set(ids) <= set(sections[section]['evidence_ids']),
                  'Figure IDs must belong to the selected section.')
            check(spec.get('kind') in ('coverage', 'comparison', 'prisma'), 'Unsupported figure type.')
            figure_id = _text(spec.get('id'), 'figure ID', 80)
            check(re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,79}', figure_id) is not None, 'Unsafe figure ID.')
            check(figure_id.casefold() not in figure_ids, 'Duplicate figure ID.')
            figure_ids.add(figure_id.casefold())
            _text(spec.get('title'), 'figure title', 200)
            if spec['kind'] == 'coverage':
                check(spec.get('group_by') in ('tema','desenlace','calidad','contexto'),
                      'Invalid coverage grouping.')
            _figures().prepare(revision, spec)
    prisma = visual_plan.get('prisma')
    check(isinstance(prisma, dict) and prisma.get('status') in ('pendiente', 'conciliado') and
          isinstance(prisma.get('reason'), str) and prisma['reason'].strip(),
          'PRISMA requires a separate reconciled, source-linked record.')
    prisma_entries = [x for x in entries if x['role'] == 'figura' and x['spec']['kind'] == 'prisma']
    check((prisma['status'] == 'conciliado') == bool(prisma_entries),
          'PRISMA status and reconciled visual entries must agree.')
    check(isinstance(visual_plan.get('limitations'), list) and
          all(isinstance(x, str) and x.strip() for x in visual_plan['limitations']),
          'Missing visual plan limitations.')
    return deepcopy(visual_plan)


def read(path):
    return json.loads(Path(path).read_text('utf-8-sig'))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    plan = commands.add_parser('propose')
    plan.add_argument('revision', type=Path)
    plan.add_argument('output', type=Path)
    verify = commands.add_parser('verify')
    verify.add_argument('revision', type=Path)
    verify.add_argument('visual_plan', type=Path)
    args = parser.parse_args()
    try:
        revision = read(args.revision)
        if args.command == 'propose':
            result = build_visual_plan(revision)
            with args.output.open('x', encoding='utf-8') as out:
                json.dump(result, out, ensure_ascii=False, indent=2, allow_nan=False)
                out.write('\n')
        else:
            validate_visual_plan(revision, read(args.visual_plan))
            print('Plan visual válido para la matriz indicada; no verifica verdad científica.')
    except (OSError, KeyError, TypeError, ValueError) as exc:
        parser.error(str(exc))


if __name__ == '__main__':
    main()
