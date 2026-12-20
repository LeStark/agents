"""Create scientific figures from frozen evidence, without model calls.

Types: coverage, comparison (explicit values only), prisma (record-level log).
Produces PNG, vector PDF, CSV, data JSON and an integrity/provenance manifest.
The figures are aids, not evidence of scientific truth or search completeness.
"""
import argparse
import csv
from collections import defaultdict
from datetime import datetime, timezone
import hashlib
import io
import json
import math
import os
from pathlib import Path
import re
import tempfile
import textwrap


SAFE_ID = re.compile(r'^[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}$')
PRISMA_STATES = ('duplicado', 'excluido_titulo_resumen', 'no_recuperado',
                 'excluido_texto_completo', 'incluido')


def require(condition, message):
    if not condition:
        raise ValueError(message)


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False).encode('utf-8')


def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def text(value, message):
    require(isinstance(value, str) and value.strip(), message)
    return value.strip()


def safe_id(value):
    require(isinstance(value, str) and SAFE_ID.fullmatch(value), 'Invalid figure ID.')
    return value


def evidence(revision, ids):
    require(isinstance(ids, list) and ids and all(isinstance(i, str) and i for i in ids)
            and len(ids) == len(set(ids)), 'Select distinct result IDs.')
    require(isinstance(revision.get('resultados'), list), 'Missing result ledger.')
    records = revision['resultados']
    require(all(isinstance(r, dict) and isinstance(r.get('id'), str) and r['id'] for r in records),
            'Malformed evidence row.')
    rows = {r['id']: r for r in records}
    require(len(rows) == len(records), 'Duplicate result IDs.')
    require(set(ids) <= rows.keys(), 'Figure refers to unknown results.')
    selected = [rows[i] for i in ids]
    sources = revision.get('fuentes', {})
    require(isinstance(sources, dict), 'Missing source ledger.')
    for row in selected:
        for k in ('estudio', 'publicacion', 'tema', 'desenlace', 'localizador'):
            text(row.get(k), f'Missing {k}.')
        require(row['publicacion'] in sources, 'Unknown source publication.')
        require(row['localizador'].upper() not in ('NV', 'NR'), 'A source locator is required.')
    return selected


def _prepare_coverage(revision, spec):
    require(spec.get('group_by', 'tema') in ('tema', 'desenlace', 'contexto', 'calidad'),
            'Unsupported grouping field.')
    field = spec.get('group_by', 'tema')
    rows = evidence(revision, spec.get('ids'))
    groups = defaultdict(lambda: {'studies': set(), 'results': [], 'publications': set()})
    for row in rows:
        label = text(row.get(field), 'Missing grouping value.')
        require(len(label) <= 120, 'Category label too long.')
        group = groups[label]
        group['studies'].add(row['estudio'])
        group['results'].append(row['id'])
        group['publications'].add(row['publicacion'])
    require(len(groups) <= 20, 'Too many groups for one figure.')
    data = [{'categoria': group, 'estudios_unicos': len(entry['studies']),
             'estudios': sorted(entry['studies']), 'ids': sorted(entry['results']),
             'publicaciones': sorted(entry['publications'])}
            for group, entry in sorted(groups.items())]
    return {'kind': 'coverage', 'group_by': field, 'rows': data,
            'unit': 'estudios únicos por categoría',
            'note': 'Un estudio puede aparecer en varias categorías; los conteos no son aditivos ni efectos.'}


def _prepare_comparison(revision, spec):
    rows = evidence(revision, spec.get('ids'))
    require(len(rows) <= 25, 'Too many results for a single comparison.')
    outcomes = {text(row.get('desenlace'), 'Missing outcome.') for row in rows}
    units = {text(row.get('unidad'), 'Missing unit.') for row in rows}
    bases = {text(row.get('base_medicion'), 'Missing measurement basis.') for row in rows}
    conditions = {text(row.get('condiciones_comparables'), 'Missing explicitly documented comparable conditions.') for row in rows}
    require(len(outcomes) == 1 and len(units) == 1 and len(bases) == 1 and len(conditions) == 1,
            'Results with different outcomes, units, bases or stated conditions cannot share an axis.')
    result = []
    for row in rows:
        value = row.get('valor')
        require(type(value) in (int, float) and math.isfinite(value),
                'Comparison requires explicit finite numerical value in the frozen evidence.')
        result.append({'id': row['id'], 'estudio': row['estudio'],
                       'publicacion': row['publicacion'], 'valor': value,
                       'unidad': row['unidad'], 'desenlace': row['desenlace'],
                       'localizador': row['localizador'], 'contexto': row.get('contexto', ''),
                       'comparador': row.get('comparador', ''),
                       'base_medicion': row['base_medicion'],
                       'condiciones_comparables': row['condiciones_comparables']})
    return {'kind': 'comparison', 'unit': next(iter(units)), 'outcome': next(iter(outcomes)),
            'base_medicion': next(iter(bases)), 'condiciones_comparables': next(iter(conditions)),
            'rows': result, 'note': 'Valores individuales reportados; no se calcula un efecto agrupado. Condiciones declaradas no certifican comparabilidad metodológica.'}


def _prepare_prisma(revision, spec):
    # Explicit record-level log; summarized totals are not a substitute for source provenance.
    records = revision.get('registros_prisma')
    require(isinstance(records, list) and records, 'No reconciled record-level PRISMA log; figure pending.')
    require(len(records) <= 100000 and all(isinstance(r, dict) for r in records), 'Invalid PRISMA log.')
    identifiers = [text(r.get('id'), 'PRISMA records require IDs.') for r in records]
    require(len(identifiers) == len(set(identifiers)), 'Duplicate PRISMA record IDs.')
    for r in records:
        require(r.get('estado') in PRISMA_STATES, 'Pending or unknown PRISMA record status.')
        require(text(r.get('fuente'), 'Each PRISMA record needs search source.').upper() not in ('NR','NV'), 'Unverified PRISMA search source.')
    require(revision.get('pendientes') == 0, 'Incomplete screening cannot produce a final PRISMA.')
    counts = {state: sum(r['estado'] == state for r in records) for state in PRISMA_STATES}
    identified = len(records)
    screened = identified - counts['duplicado']
    sought = screened - counts['excluido_titulo_resumen']
    assessed = sought - counts['no_recuperado']
    require(assessed == counts['excluido_texto_completo'] + counts['incluido'], 'PRISMA counts do not reconcile.')
    # Cross-check the existing screening ledger whenever it is present. It must
    # describe exactly the nonduplicate universe, not silently omit records.
    screening = revision.get('cribado')
    require(isinstance(screening, list) and len(screening) == screened,
            'Screening ledger count differs from deduplicated PRISMA universe.')
    screening_ids = [text(r.get('id'), 'Screening rows need IDs.') for r in screening]
    require(len(set(screening_ids)) == len(screening_ids), 'Duplicate screening IDs.')
    require(set(screening_ids) == {r['id'] for r in records if r['estado'] != 'duplicado'},
            'Screening ledger IDs do not match PRISMA records.')
    # Each terminal record must carry a provenance locator. Explicitly record
    # the state; no coercion from free-text labels.
    for r in records:
        require(text(r.get('localizador'), 'PRISMA decisions require a source locator.').upper() not in ('NR','NV'), 'Unverified PRISMA decision locator.')
    screening_by_id = {r['id']: r for r in screening}
    for r in records:
        if r['estado'] != 'duplicado':
            require(screening_by_id[r['id']].get('estado') == r['estado'], 'PRISMA decision conflicts with screening ledger.')
    return {'kind': 'prisma', 'rows': [
        {'etapa': 'Registros identificados', 'n': identified},
        {'etapa': 'Duplicados retirados', 'n': counts['duplicado']},
        {'etapa': 'Registros cribados', 'n': screened},
        {'etapa': 'Excluidos por título/resumen', 'n': counts['excluido_titulo_resumen']},
        {'etapa': 'Textos buscados', 'n': sought},
        {'etapa': 'Textos no recuperados', 'n': counts['no_recuperado']},
        {'etapa': 'Textos evaluados', 'n': assessed},
        {'etapa': 'Excluidos a texto completo', 'n': counts['excluido_texto_completo']},
        {'etapa': 'Registros incluidos', 'n': counts['incluido']}],
        'record_ids': sorted(identifiers),
        'unit': 'registros',
        'note': 'Reconciliación del registro suministrado; no certifica exhaustividad ni revisión sistemática.'}


def prepare(revision, spec):
    require(isinstance(revision, dict) and isinstance(spec, dict), 'Revision and spec must be JSON objects.')
    kind = spec.get('kind')
    require(kind in ('coverage', 'comparison', 'prisma'), 'Unknown figure kind.')
    allowed = {'id', 'kind', 'title', 'ids', 'group_by', 'referencia', 'leyenda'}
    require(not set(spec) - allowed, 'Unknown figure specification fields.')
    safe_id(spec.get('id'))
    title = text(spec.get('title'), 'Figure title required.')
    require(len(title) <= 140, 'Figure title too long.')
    data = {'coverage': _prepare_coverage, 'comparison': _prepare_comparison,
            'prisma': _prepare_prisma}[kind](revision, spec)
    return {'version': 1, 'id': spec['id'], 'title': title,
            'revision_sha256': digest(revision), 'simulado': bool(revision.get('simulado')),
            **data}


def _figure(data):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib.ticker import MaxNLocator
    rows = data['rows']
    n = len(rows)
    height = max(3.7, 1.8 + n * .42)
    if data['kind'] == 'prisma':
        height = 7.0
    fig, ax = plt.subplots(figsize=(9.0, height), layout='constrained')
    # Reserve space outside the axes for the explanatory note; otherwise the
    # x-axis label can overlap it after Word/PDF scaling.
    fig.set_layout_engine('constrained', rect=(0, .12, 1, .88))
    title = data['title'] + (' [SIMULADO]' if data['simulado'] else '')
    ax.set_title(title, loc='left', fontsize=12, weight='bold', wrap=True)
    if data['kind'] == 'coverage':
        ax.barh(range(n), [r['estudios_unicos'] for r in rows], color='#176b78')
        ax.set_yticks(range(n), [textwrap.fill(r['categoria'], 35) for r in rows])
        ax.invert_yaxis()
        ax.set_xlabel('Estudios únicos por categoría')
        ax.xaxis.set_major_locator(MaxNLocator(integer=True))
        ax.set_xlim(left=0)
        ax.bar_label(ax.containers[0], padding=3)
    elif data['kind'] == 'comparison':
        ax.scatter([r['valor'] for r in rows], range(n), color='#176b78', zorder=3)
        labels = [f"{r['id']} · {r['estudio']} · {r['publicacion']}" for r in rows]
        ax.set_yticks(range(n), labels)
        ax.invert_yaxis()
        ax.set_xlabel(f"{data['outcome']} ({data['unit']})")
        ax.grid(axis='x', alpha=.25)
    else:
        # Main stages remain central; exclusions branch out to the right.
        ax.axis('off')
        lookup = {r['etapa']: r['n'] for r in rows}
        main = [('Registros identificados', 'Duplicados retirados'),
                ('Registros cribados', 'Excluidos por título/resumen'),
                ('Textos buscados', 'Textos no recuperados'),
                ('Textos evaluados', 'Excluidos a texto completo'),
                ('Registros incluidos', None)]
        for i, (stage, excluded) in enumerate(main):
            y = .91 - i * .19
            ax.text(.34, y, f"{stage}\n(n = {lookup[stage]})", transform=ax.transAxes,
                    ha='center', va='center', fontsize=9,
                    bbox={'boxstyle':'round,pad=0.4','facecolor':'#e6f2f3','edgecolor':'#176b78'})
            if excluded:
                ax.text(.77, y-.07, f"{excluded}\n(n = {lookup[excluded]})",
                        transform=ax.transAxes, ha='center', va='center', fontsize=8,
                        bbox={'boxstyle':'round,pad=0.3','facecolor':'#f5f5f5','edgecolor':'#777777'})
                ax.annotate('', xy=(.61,y-.07), xytext=(.34,y-.07), xycoords='axes fraction',
                            arrowprops={'arrowstyle':'->','color':'#777777'})
            if i < len(main)-1:
                ax.annotate('', xy=(.34,y-.145), xytext=(.34,y-.055), xycoords='axes fraction',
                            arrowprops={'arrowstyle':'->','color':'#176b78'})
    fig.text(.02, .015, textwrap.fill(data['note'], 100), fontsize=7, color='#3f4b50', va='bottom')
    return fig


def create(revision, spec, output_dir):
    """Create one bounded bundle; never replace an existing output directory."""
    data = prepare(revision, spec)
    output = Path(output_dir).absolute()
    require(not output.exists() and not output.is_symlink(), 'Output directory already exists.')
    require(output.parent.is_dir() and not output.parent.is_symlink(), 'Invalid output parent.')
    fig = _figure(data)
    import matplotlib.pyplot as plt
    try:
        with tempfile.TemporaryDirectory(prefix='.visual-', dir=output.parent) as tmp:
            stage = Path(tmp) / 'bundle'
            stage.mkdir()
            name = safe_id(data['id'])
            png, pdf = stage / (name+'.png'), stage / (name+'.pdf')
            fig.savefig(png, dpi=300, facecolor='white', metadata={'Software': 'Lestark Einstein'})
            epoch = datetime(2000, 1, 1, tzinfo=timezone.utc)
            fig.savefig(pdf, format='pdf', facecolor='white',
                        metadata={'Creator': 'Lestark Einstein', 'CreationDate': epoch, 'ModDate': epoch})
            json_path = stage / (name+'.data.json')
            json_path.write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False)+'\n', encoding='utf8')
            csv_path = stage / (name+'.data.csv')
            fieldnames = list(dict.fromkeys(k for row in data['rows'] for k in row))
            with csv_path.open('w', encoding='utf-8-sig', newline='') as f:
                writer = csv.DictWriter(f, fieldnames=fieldnames)
                writer.writeheader()
                for row in data['rows']:
                    def csv_safe(v):
                        if isinstance(v, (list, dict)):
                            v = json.dumps(v, ensure_ascii=False)
                        if isinstance(v, str) and v.lstrip().startswith(('=', '+', '-', '@')):
                            v = "'" + v
                        return v
                    writer.writerow({k: csv_safe(v) for k, v in row.items()})
            files = []
            for path in sorted(stage.iterdir()):
                raw = path.read_bytes()
                files.append({'path': path.name, 'sha256': hashlib.sha256(raw).hexdigest(), 'bytes': len(raw)})
            publications = sorted({p for row in data['rows'] for p in
                                   (row.get('publicaciones', []) if isinstance(row.get('publicaciones'), list)
                                    else [])} | {row['publicacion'] for row in data['rows'] if row.get('publicacion')})
            if data['kind'] == 'prisma':
                publications = []
            reference = spec.get('referencia')
            caption = spec.get('leyenda')
            if reference is not None or caption is not None:
                text(reference, 'Figure reference required.')
                text(caption, 'Figure caption required.')
                if data['kind'] == 'prisma':
                    evidence(revision, spec.get('ids'))
                    require('Registro de cribado' in caption, 'PRISMA caption must identify its screening log.')
                else:
                    require(all(pid in caption for pid in publications), 'Caption must identify all source IDs.')
            png_hash = next(f['sha256'] for f in files if f['path'] == name+'.png')
            element = ({'tipo':'figura', 'ids':list(spec['ids']), 'referencia':reference,
                        'fuente':'Registro de cribado' if data['kind']=='prisma' else '; '.join(publications), 'leyenda':caption,
                        'archivo':name+'.png', 'sha256':png_hash}
                       if reference is not None and caption is not None else None)
            if element:
                require(element['fuente'] in caption, 'Caption must include source string exactly.')
                element['scientific'] = {'spec':spec, 'revision_sha256':data['revision_sha256']}
            manifest = {'version': 1, 'id': name, 'kind': data['kind'],
                        'revision_sha256': data['revision_sha256'], 'spec_sha256': digest(spec),
                        'ids': list(spec.get('ids', [])), 'publicaciones': publications,
                        'files': files, 'limitations': data['note'],
                        'generator_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                        'matplotlib_version': __import__('matplotlib').__version__,
                        'figure_png': name+'.png', 'figure_pdf': name+'.pdf',
                        'elemento_figura': element}
            (stage/'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2)+'\n', encoding='utf8')
            os.rename(stage, output)
    finally:
        plt.close(fig)
    return manifest


def verify_generated(revision, spec, image_bytes):
    """Re-render a PNG from the frozen inputs and reject changed pixel data.

    Exact pixels deliberately fail closed when rendering environments/fonts differ.
    Regenerate the figure and validate the new manuscript in that environment.
    """
    from PIL import Image
    require(isinstance(image_bytes, bytes), 'Expected PNG bytes.')
    data = prepare(revision, spec)
    fig = _figure(data)
    import matplotlib.pyplot as plt
    try:
        sink = io.BytesIO()
        fig.savefig(sink, format='png', dpi=300, facecolor='white',
                    metadata={'Software':'Lestark Einstein'})
        sink.seek(0)
        with Image.open(sink) as expected, Image.open(io.BytesIO(image_bytes)) as actual:
            require(actual.format == 'PNG' and expected.size == actual.size,
                    'Generated figure format or dimensions differ.')
            expected.load(); actual.load()
            require(expected.convert('RGBA').tobytes() == actual.convert('RGBA').tobytes(),
                    'Generated figure pixels differ from frozen evidence.')
    finally:
        plt.close(fig)
    return True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('revision', type=Path)
    parser.add_argument('spec', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    try:
        revision = json.loads(args.revision.read_text(encoding='utf-8-sig'))
        spec = json.loads(args.spec.read_text(encoding='utf-8-sig'))
        print(json.dumps(create(revision, spec, args.output), ensure_ascii=False, indent=2))
    except (ValueError, TypeError, KeyError, OSError, ImportError) as exc:
        parser.error(str(exc))

if __name__ == '__main__':
    main()
