"""Export a validated manuscript locally; no model, TeX execution or network calls.

LaTeX is source only. Illustrations are SVG counts computed from frozen evidence,
not generated code or invented observations. Word/PDF use the existing renderer.
"""
import argparse
from hashlib import sha256
from html import escape as xml_escape
import importlib.util
import json
from pathlib import Path, PurePosixPath, PureWindowsPath
import re
import shutil
import unicodedata
from tempfile import TemporaryDirectory
from zipfile import ZipFile
import xml.etree.ElementTree as ET


FORMATS = ('latex', 'docx', 'pdf')
MAX_ASSET = 25_000_000
SAFE_PART = re.compile(r'[A-Za-z0-9][A-Za-z0-9_. -]{0,127}\Z')
FIGURE_ID = re.compile(r'[A-Za-z0-9][A-Za-z0-9_-]{0,47}\Z')
GROUP_FIELDS = {'tema', 'desenlace', 'calidad', 'contexto'}
ESCAPES = {
    '\\': r'\textbackslash{}', '{': r'\{', '}': r'\}', '$': r'\$',
    '&': r'\&', '#': r'\#', '%': r'\%', '_': r'\_',
    '~': r'\textasciitilde{}', '^': r'\textasciicircum{}',
}


def digest(data):
    return sha256(json.dumps(data, sort_keys=True, ensure_ascii=False,
                             allow_nan=False).encode('utf-8')).hexdigest()


def json_bytes(data):
    return (json.dumps(data, sort_keys=True, ensure_ascii=False, indent=2,
                       allow_nan=False) + '\n').encode('utf-8')


def require(condition, explanation):
    if not condition:
        raise ValueError(explanation)


def text(value):
    require(isinstance(value, str) and bool(value.strip()), 'Expected nonempty text.')
    require(not any(ord(c) < 32 and c not in '\r\n\t' for c in value),
            'Control characters are not accepted.')
    return value


def tex_escape(value):
    """Never interpolate raw LaTeX, even in headings, labels and bibliography."""
    value = ' '.join(text(value).split())
    return ''.join(ESCAPES.get(c, c) for c in value)


def relative(name):
    require(isinstance(name, str) and '\\' not in name, 'Unsafe relative path.')
    p = PurePosixPath(name)
    parts = name.split('/')
    require(not p.is_absolute() and not PureWindowsPath(name).drive
            and all(SAFE_PART.fullmatch(part) and part not in ('.', '..')
                    and not part.endswith(('.', ' ')) for part in parts)
            and not any(PureWindowsPath(part).is_reserved() for part in parts),
            'Unsafe relative path: ' + name)
    return p


def file_in(root, name):
    """Disallow all symlinks, including intermediate directories."""
    p = Path(root)
    require(p.is_dir() and not p.is_symlink(), 'Invalid bundle directory.')
    for part in relative(name).parts:
        p = p / part
        require(not p.is_symlink(), 'Symbolic link not accepted: ' + name)
    require(p.is_file(), 'Missing regular file: ' + name)
    return p


def gate(article, validation, revision=None):
    require(isinstance(article, dict) and isinstance(validation, dict),
            'Article and validation must be objects.')
    revision_hash = article['editorial']['revision_sha256']
    require(re.fullmatch(r'[0-9a-f]{64}', revision_hash) is not None,
            'Invalid evidence digest.')
    if revision is not None:
        require(digest(revision) == revision_hash, 'Frozen evidence differs.')
    require(validation.get('stage') == 'validate' and validation.get('status') == 'pass'
            and validation.get('blockers') == []
            and validation.get('revision_sha256') == revision_hash
            and validation.get('manuscript_sha256') == digest(article),
            'Export requires the passing validation for this exact manuscript.')
    return revision_hash


def formats_list(formats):
    require(isinstance(formats, (list, tuple)) and bool(formats)
            and all(f in FORMATS for f in formats)
            and len(set(formats)) == len(formats), 'Choose unique supported formats.')
    # PDF is always produced by the Word renderer, never by a TeX subprocess.
    return [f for f in FORMATS if f in formats or (f == 'docx' and 'pdf' in formats)]


def figure_assets(article):
    """Map original author-supplied PNG/JPEG paths to fixed names in export."""
    require(isinstance(article['cuerpo'], list) and article['cuerpo'], 'Missing article body.')
    result = {}
    for i, block in enumerate(article['cuerpo'], 1):
        if isinstance(block, dict) and block.get('tipo') == 'figura':
            source = block['archivo']
            suffix = relative(source).suffix.lower()
            require(suffix in ('.png', '.jpeg', '.jpg'), 'Only PNG or JPEG figures are accepted.')
            # Avoid case-folded aliases on case-insensitive filesystems.
            fingerprint = block.get('sha256')
            require(isinstance(fingerprint, str) and re.fullmatch(r'[0-9a-f]{64}', fingerprint),
                    'Existing figures need a SHA-256 bound to the validated manuscript.')
            prior = next((k for k in result if k.casefold() == source.casefold()), None)
            require(prior is None or prior == source, 'Case-conflicting figure paths.')
            result.setdefault(source, 'figures/author-%03d%s' % (i, suffix))
    return result


def expected_asset_hashes(article):
    result = {}
    for block in article['cuerpo']:
        if isinstance(block, dict) and block.get('tipo') == 'figura':
            source, fingerprint = block['archivo'], block['sha256']
            require(source not in result or result[source] == fingerprint,
                    'Conflicting manuscript hashes for one figure.')
            result[source] = fingerprint
    return result


def verify_generated_assets(revision, article, raw_assets):
    """Re-render tagged scientific figures; regular author figures remain supported."""
    tagged = [b for b in article['cuerpo'] if isinstance(b, dict) and
              b.get('tipo') == 'figura' and b.get('scientific') is not None]
    if not tagged:
        return
    require(revision is not None, 'Frozen evidence required to verify generated figures.')
    helper = _runtime_paths().load(__file__, 'lestark-manuscript-engine',
                                  'scientific_figures.py', '_einstein_scientific_visuals')
    for block in tagged:
        provenance = block['scientific']
        require(provenance['revision_sha256'] == digest(revision), 'Stale figure evidence.')
        helper.verify_generated(revision, provenance['spec'], raw_assets[block['archivo']])


def image_bytes(path):
    require(path.stat().st_size <= MAX_ASSET, 'Figure exceeds the size limit.')
    raw = path.read_bytes()
    if path.suffix.lower() == '.png':
        require(raw.startswith(b'\x89PNG\r\n\x1a\n') and raw[12:16] == b'IHDR',
                'Invalid PNG signature.')
    else:
        require(raw.startswith(b'\xff\xd8\xff') and raw.endswith(b'\xff\xd9'),
                'Invalid JPEG signature.')
    return raw


def table_source(block):
    rows = block['filas']
    require(isinstance(rows, list) and rows and isinstance(rows[0], list) and rows[0]
            and len(rows[0]) <= 20 and len(rows) <= 200
            and all(isinstance(row, list) and len(row) == len(rows[0]) for row in rows),
            'Invalid rectangular table.')
    def cell(value):
        require(isinstance(value, (str, int, float, bool)) or value is None, 'Invalid table value.')
        return tex_escape(str(value)) if value is not None and str(value).strip() else ''
    lines = [r'\begin{table}[ht]', r'\centering',
             r'\caption{' + tex_escape(block['titulo']) + '}',
             r'\begin{tabular}{' + 'l' * len(rows[0]) + '}', r'\hline']
    for index, row in enumerate(rows):
        lines.append(' & '.join(cell(value) for value in row) + r' \\')
        if not index:
            lines.append(r'\hline')
    return lines + [r'\hline', r'\end{tabular}', r'\end{table}']


def latex_source(article):
    """Return deterministic generic article source, not a venue certification."""
    assets = figure_assets(article)
    lines = [r'\documentclass[12pt]{article}', r'\usepackage[T1]{fontenc}',
             r'\usepackage[utf8]{inputenc}', r'\usepackage{graphicx}',
             r'\usepackage[margin=1in]{geometry}', r'\usepackage{setspace}',
             r'\doublespacing', r'\title{' + tex_escape(article['titulo']) + '}',
             r'\author{' + (tex_escape(article['autores']) if article.get('autores') else '') + '}',
             r'\date{}', r'\begin{document}', r'\maketitle']
    if article.get('afiliaciones'):
        lines.extend([r'\noindent ' + tex_escape(article['afiliaciones']), ''])
    if article.get('resumen'):
        lines.extend([r'\begin{abstract}', tex_escape(article['resumen']), r'\end{abstract}', ''])
    if article.get('claves'):
        require(isinstance(article['claves'], list), 'Keywords must be a list.')
        lines.extend([r'\noindent\textbf{Keywords:} ' + ', '.join(
            tex_escape(word) for word in article['claves']), ''])
    for block in article['cuerpo']:
        if isinstance(block, str):
            lines.extend([tex_escape(block), ''])
            continue
        require(isinstance(block, dict), 'Invalid article block.')
        kind = block['tipo']
        if kind in ('h1', 'h2', 'h3', 'etiqueta'):
            cmd = {'h1': 'section', 'h2': 'subsection', 'h3': 'subsubsection',
                   'etiqueta': 'section*'}[kind]
            lines.extend(['\\' + cmd + '{' + tex_escape(block['texto']) + '}', ''])
        elif kind in ('texto', 'resumen', 'claves', 'leyenda'):
            lines.extend([tex_escape(block['texto']), ''])
        elif kind == 'tabla':
            lines.extend(table_source(block) + [''])
        elif kind == 'figura':
            lines.extend([r'\begin{figure}[ht]', r'\centering',
                          r'\includegraphics[width=\linewidth]{' + assets[block['archivo']] + '}',
                          r'\caption{' + tex_escape(block['leyenda']) + '}',
                          r'\end{figure}', ''])
        else:
            raise ValueError('Unsupported block: ' + kind)
    if article.get('referencias'):
        require(isinstance(article['referencias'], list), 'References must be a list.')
        lines.append(r'\section*{References}')
        for ref in article['referencias']:
            lines.extend([r'\noindent ' + tex_escape(ref) + r'\par', ''])
    for key, heading in [('highlights', 'Highlights'), ('contribuciones', 'Author Statement')]:
        if article.get(key):
            lines.append(r'\section*{' + heading + '}')
            values = article[key] if key == 'highlights' else [article[key]]
            require(isinstance(values, list), 'Invalid author statement or highlights.')
            for value in values:
                lines.extend([tex_escape(value), ''])
    return ('\n'.join(lines + [r'\end{document}', ''])).encode('utf-8')


def figure_data(revision, spec):
    """Only count unique study IDs per observed category; never invent effects."""
    require(isinstance(spec, dict) and set(spec) == {'id', 'title', 'ids', 'group_by'},
            'Figure needs id, title, ids and group_by only.')
    require(isinstance(spec['id'], str) and FIGURE_ID.fullmatch(spec['id']),
            'Invalid figure ID.')
    require(len(text(spec['title'])) <= 180 and spec['group_by'] in GROUP_FIELDS,
            'Invalid figure title or grouping field.')
    ids = spec['ids']
    rows = revision['resultados']
    by_id = {row['id']: row for row in rows}
    require(len(by_id) == len(rows), 'Duplicate evidence row IDs.')
    require(isinstance(ids, list) and bool(ids) and len(ids) <= 10_000
            and all(isinstance(value, str) and value in by_id for value in ids)
            and len(set(ids)) == len(ids), 'All figure IDs must identify distinct frozen evidence rows.')
    groups = {}
    for rid in ids:
        row = by_id[rid]
        group = text(row[spec['group_by']])
        require(len(group) <= 180, 'Figure label is too long.')
        record = groups.setdefault(group, {'study_ids': set(), 'evidence_ids': []})
        record['study_ids'].add(text(row['estudio']))
        record['evidence_ids'].append(rid)
    require(len(groups) <= 24, 'Use no more than 24 observed categories.')
    return {'id': spec['id'], 'title': spec['title'], 'metric': 'unique_studies_per_category',
            'group_by': spec['group_by'], 'revision_sha256': digest(revision),
            'simulated': bool(revision.get('simulado')),
            'categories': [{'label': key, 'count': len(record['study_ids']),
                            'study_ids': sorted(record['study_ids']),
                            'evidence_ids': sorted(record['evidence_ids'])}
                           for key, record in sorted(groups.items())],
            'note': 'A study may occur in multiple categories; counts are not additive or effect estimates.'}


def svg_source(data):
    """Fixed SVG elements, escaped text, no markup/scripts/URLs supplied by user."""
    title = xml_escape(data['title'])
    records = data['categories']
    width = 1200
    bar_left = 440
    row_height = 43
    height = 125 + len(records) * row_height
    scale = 620 / max(record['count'] for record in records)
    lines = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
             f'viewBox="0 0 {width} {height}" role="img">',
             f'<title>{title}</title>',
             '<rect width="100%" height="100%" fill="white"/>',
             '<g font-family="sans-serif" fill="#172b3b">',
             f'<text x="20" y="30" font-size="20" font-weight="bold">{title}</text>',
             '<text x="20" y="56" font-size="15">Unique studies per category</text>']
    if data['simulated']:
        lines.append('<text x="920" y="56" font-size="15" font-weight="bold">SIMULATED</text>')
    for i, record in enumerate(records):
        y = 78 + i * row_height
        label = record['label']
        # The companion JSON preserves full labels and source row IDs.
        short = xml_escape(label if len(label) <= 42 else label[:39] + '…')
        w = record['count'] * scale
        lines.extend([f'<text x="20" y="{y+19}" font-size="14">{short}</text>',
                      f'<rect x="{bar_left}" y="{y}" width="{w:.2f}" height="24" fill="#176b78"/>',
                      f'<text x="{bar_left+w+8:.2f}" y="{y+19}" font-size="14">{record["count"]}</text>'])
    lines.extend([f'<text x="20" y="{height-18}" font-size="13">'
                  f'{xml_escape(data["note"])}</text>', '</g>', '</svg>', ''])
    return '\n'.join(lines).encode('utf-8')


def figure_outputs(revision, specifications):
    require(isinstance(specifications, list) and len(specifications) <= 20,
            'Figure specifications must be a list of up to 20 figures.')
    require(not specifications or revision is not None, 'Frozen evidence required for figures.')
    outputs = {}
    seen = set()
    for spec in specifications:
        data = figure_data(revision, spec)
        ident = data['id']
        require(ident.casefold() not in seen, 'Duplicate figure ID.')
        seen.add(ident.casefold())
        prefix = 'figures/evidence-' + ident
        outputs[prefix + '.json'] = json_bytes(data)
        outputs[prefix + '.svg'] = svg_source(data)
    return outputs


def article_paragraphs(article, meta):
    """Replicate the existing renderer's text contract, including table cells."""
    order = meta.get('orden')
    canonical = ['titulo', 'autores', 'afiliaciones', 'resumen', 'claves', 'cuerpo', 'referencias']
    require(isinstance(order, list) and len(order) == len(set(order))
            and not (set(order) - set(canonical)) and
            set(key for key in canonical if article.get(key)) <= set(order),
            'Word block order is incomplete or invalid.')
    labels = {'resumen': 'Abstract' if article.get('idioma') == 'en' else 'Resumen',
              'claves': 'Keywords' if article.get('idioma') == 'en' else 'Palabras clave',
              'referencias': 'References' if article.get('idioma') == 'en' else 'Referencias'}
    labels.update(article.get('etiquetas', {}))
    expected = []
    counters = [0, 0, 0]
    for key in order:
        value = article.get(key)
        if not value:
            continue
        if key == 'cuerpo':
            for block in value:
                if isinstance(block, str):
                    expected.append(block)
                    continue
                kind = block['tipo']
                if kind in ('h1','h2','h3'):
                    title = block['texto']
                    level = int(kind[1])
                    counters[level-1] += 1
                    counters[level:] = [0] * (3-level)
                    if meta.get('origen') == 'predeterminada' and not re.match(r'^\d+(\.\d+)*[.)]?\s', title):
                        title = '.'.join(map(str, counters[:level])) + '. ' + title
                    expected.append(title)
                elif kind == 'tabla':
                    expected.append(block['titulo'])
                    expected.extend(str(cell) for row in block['filas'] for cell in row)
                elif kind == 'figura':
                    expected.append(block['leyenda'])
                else:
                    expected.append(block['texto'])
        elif key == 'claves':
            expected.append((labels[key] + '   ' if labels[key] else '') + ', '.join(value))
        elif key in ('resumen','referencias'):
            if labels[key]:
                expected.append(labels[key])
            if key == 'referencias':
                expected.extend(re.sub(r'\*([^*\n]+)\*', r'\1', ref) for ref in value)
            else:
                expected.append(value)
        else:
            expected.append(value)
    return expected


def normalized(value):
    return ' '.join(unicodedata.normalize('NFKC', value).split())


def verify_docx(path, expected=None):
    require(path.stat().st_size <= 100_000_000, 'Word file too large.')
    with ZipFile(path) as archive:
        require(len(archive.infolist()) <= 2000 and
                sum(info.file_size for info in archive.infolist()) <= 150_000_000,
                'Word archive exceeds safe inspection limits.')
        require(not any(name.lower().endswith('vbaproject.bin') for name in archive.namelist()),
                'Macro-enabled document is not accepted.')
        raw = archive.read('word/document.xml')
        require(b'<!DOCTYPE' not in raw, 'Word DTD is not accepted.')
        root = ET.fromstring(raw)
        ns = {'w': 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'}
        # A run may represent tabs or line breaks as separate elements.
        tag = '{' + ns['w'] + '}'
        paragraphs = []
        for paragraph in root.findall('.//w:p', ns):
            paragraphs.append(''.join(node.text or '' if node.tag == tag + 't' else ' '
                                      for node in paragraph.iter()
                                      if node.tag in (tag+'t',tag+'br',tag+'tab',tag+'cr')))
        require(bool(paragraphs), 'Word document is empty.')
        if expected is not None:
            require([normalized(p) for p in paragraphs if normalized(p)] ==
                    [normalized(p) for p in expected if normalized(p)],
                    'Word text/order differs from the validated manuscript.')


def verify_pdf(path, expected, page_count):
    """Reopen PDF and check extracted text, not merely its magic bytes."""
    from pypdf import PdfReader
    reader = PdfReader(path)
    require(not reader.is_encrypted and 0 < len(reader.pages) == page_count,
            'PDF page count or encryption differs from renderer metadata.')
    extracted = '\n'.join(page.extract_text() or '' for page in reader.pages)
    compact = normalized(extracted).replace(' ', '').replace('\u00ad', '')
    # Exclude standalone page and line numbers from an alternate comparison.
    spaced = normalized('\n'.join(line for line in extracted.splitlines()
                                   if not line.strip().isdigit())).replace(' ', '').replace('\u00ad', '')
    for value in expected:
        probe = normalized(value).replace(' ', '').replace('\u00ad', '')
        require(not any(ch.isalpha() for ch in probe) or probe in compact or probe in spaced,
                'PDF text differs from the validated manuscript.')



def verified_inventory(bundle):
    root = Path(bundle)
    require(root.is_dir() and not root.is_symlink(), 'Invalid bundle root.')
    inventory = {}
    directories = set()
    for p in sorted(root.rglob('*')):
        name = p.relative_to(root).as_posix()
        relative(name)
        require(not p.is_symlink(), 'Symbolic links are not accepted in export bundles.')
        if p.is_dir():
            directories.add(name)
            continue
        require(p.is_file() and p.stat().st_size <= 100_000_000, 'Invalid or oversized export.')
        if name == 'export.json':
            continue
        require(name.casefold() not in (key.casefold() for key in inventory),
                'Case-conflicting export files.')
        raw = p.read_bytes()
        inventory[name] = {'path': name, 'sha256': sha256(raw).hexdigest(), 'bytes': len(raw)}
    expected_dirs = {parent.as_posix() for name in inventory
                     for parent in PurePosixPath(name).parents if parent != PurePosixPath('.')}
    require(directories == expected_dirs, 'Unexpected directories in export bundle.')
    return inventory


def verify_bundle(bundle_dir, article, validation, revision=None):
    """Recheck a bundle, including deterministic source/figures and exact file set.

    This checks linkage and export integrity, not scientific truth or PDF layout.
    The engine must independently re-evaluate the validation artifact.
    """
    root = Path(bundle_dir)
    revision_hash = gate(article, validation, revision)
    manifest = json.loads(file_in(root, 'export.json').read_text(encoding='utf-8'))
    require(manifest.get('stage') == 'export' and manifest.get('status') == 'complete'
            and manifest.get('revision_sha256') == revision_hash
            and manifest.get('manuscript_sha256') == digest(article)
            and manifest.get('validation_sha256') == digest(validation),
            'Export does not bind the validated manuscript.')
    formats = formats_list(manifest.get('formats'))
    require(formats == manifest['formats'], 'Format declaration is not normalized.')
    require(manifest.get('latex_compilation') == ('source_only' if 'latex' in formats else 'not_requested'),
            'Unexpected LaTeX compilation declaration.')
    specs = manifest.get('figure_specs', [])
    figure_expected = figure_outputs(revision, specs)
    assets = figure_assets(article)
    expected = set(figure_expected) | set(assets.values())
    if 'latex' in formats:
        expected.add('manuscript.tex')
        require(file_in(root, 'manuscript.tex').read_bytes() == latex_source(article),
                'LaTeX differs from deterministic manuscript source.')
    for name, raw in figure_expected.items():
        require(file_in(root, name).read_bytes() == raw, 'Figure differs from frozen evidence.')
    asset_hashes = expected_asset_hashes(article)
    for source, name in assets.items():
        raw = image_bytes(file_in(root, name))
        require(sha256(raw).hexdigest() == asset_hashes[source], 'Figure digest differs from manuscript.')
    verify_generated_assets(revision, article, {source:file_in(root, name).read_bytes() for source,name in assets.items()})
    if 'docx' in formats:
        expected.update({'Articulo.docx', 'formato.json'})
        meta = json.loads(file_in(root, 'formato.json').read_text('utf-8'))
        expected_text = article_paragraphs(article, meta)
        verify_docx(file_in(root, 'Articulo.docx'), expected_text)
        if assets:
            with ZipFile(file_in(root, 'Articulo.docx')) as word:
                embedded = {sha256(word.read(n)).hexdigest() for n in word.namelist() if n.startswith('word/media/')}
            require(set(asset_hashes.values()) <= embedded, 'Word is missing a validated figure.')
        require(meta.get('entrada_sha256') == sha256(json_bytes(article)).hexdigest()
                and meta.get('revision_sha256') == revision_hash, 'Word metadata input differs.')
        for name, key in [('Highlights.docx', 'highlights'), ('Author Statement.docx', 'contribuciones')]:
            if article.get(key):
                expected.add(name)
                appendix = ['Highlights', *article[key]] if key == 'highlights' else ['Author Statement', article[key]]
                verify_docx(file_in(root, name), appendix)
        if 'pdf' in formats:
            expected.add('Articulo.pdf')
            verify_pdf(file_in(root, 'Articulo.pdf'), expected_text, meta['conteos']['paginas_pdf'])
            if assets:
                import pymupdf
                with pymupdf.open(file_in(root, 'Articulo.pdf')) as document:
                    require(sum(len(page.get_images()) for page in document) >= len(assets), 'PDF is missing figures.')
        office_files = {name for name in expected if name.endswith(('.docx', '.pdf'))}
        require(meta.get('salidas') == {name: sha256(file_in(root, name).read_bytes()).hexdigest()
                                       for name in office_files},
                'Word/PDF renderer metadata does not match output.')
    inventory = verified_inventory(root)
    require(set(inventory) == expected, 'Missing or unapproved export files.')
    require(manifest.get('files') == [inventory[name] for name in sorted(inventory)],
            'Export file digest or size mismatch.')
    return manifest


def write_new(root, name, data):
    out = root.joinpath(*relative(name).parts)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open('xb') as handle:
        handle.write(data)



def _runtime_paths():
    # Isolated Python (-I) omits the script directory from sys.path.
    target = Path(__file__).absolute().with_name("runtime_paths.py")
    if any(p.is_symlink() or getattr(p, "is_junction", lambda: False)()
           for p in (target, target.parent, target.parents[1], target.parents[2])):
        raise ValueError("Linked runtime helper is not trusted.")
    spec = importlib.util.spec_from_file_location("_einstein_runtime_paths", target)
    if spec is None or spec.loader is None:
        raise ValueError("Missing manuscript-engine runtime helper.")
    helper = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(helper)
    return helper


def render_office(article, root, asset_bytes, template, pdf):
    renderer = _runtime_paths().load(__file__, 'lestark-scientific-report', 'articulo.py',
                                    'einstein_existing_article_renderer')
    # Ensure only explicitly authorized PNG/JPEG assets are available to the renderer.
    with TemporaryDirectory() as tmp:
        work = Path(tmp)
        article_path = work / 'manuscript-input.json'
        article_path.write_bytes(json_bytes(article))
        for name, raw in asset_bytes.items():
            write_new(work, name, raw)
        target = work / 'office-output'
        renderer.render(article_path, target, template, pdf=pdf)
        for item in sorted(target.iterdir()):
            require(item.is_file() and not item.is_symlink(), 'Unexpected renderer result.')
            write_new(root, item.name, item.read_bytes())


def export_bundle(revision, article, validation, output, *, formats=('latex',),
                  figure_specs=None, assets_root=None, template=None):
    revision_hash = gate(article, validation, revision)
    formats = formats_list(formats)
    specs = [] if figure_specs is None else figure_specs
    figures = figure_outputs(revision, specs)
    assets = figure_assets(article)
    require(not assets or assets_root is not None,
            'Existing figure blocks require authorized --assets-root.')
    raw_assets = {name: image_bytes(file_in(Path(assets_root), name)) for name in assets}
    hashes = expected_asset_hashes(article)
    verify_generated_assets(revision, article, raw_assets)
    require(all(sha256(raw).hexdigest() == hashes[name] for name, raw in raw_assets.items()),
            'Figure digest differs from validated manuscript.')
    require(template is None or 'docx' in formats, 'A template requires DOCX/PDF output.')
    if template is not None:
        template = Path(template)
        require(template.is_file() and not template.is_symlink() and template.suffix.lower() == '.docx',
                'Invalid user Word template.')
    output = Path(output)
    require(not output.exists() and not output.is_symlink(), 'Choose a new output directory.')
    # Reserve a new output directory atomically only after staging and verification.
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent.resolve()) as tmp:
        stage = Path(tmp) / 'bundle'
        stage.mkdir()
        for source, name in assets.items():
            write_new(stage, name, raw_assets[source])
        for name, raw in figures.items():
            write_new(stage, name, raw)
        if 'latex' in formats:
            write_new(stage, 'manuscript.tex', latex_source(article))
        if 'docx' in formats:
            render_office(article, stage, raw_assets, template, 'pdf' in formats)
        inventory = verified_inventory(stage)
        manifest = {'stage': 'export', 'status': 'complete',
                    'revision_sha256': revision_hash, 'manuscript_sha256': digest(article),
                    'validation_sha256': digest(validation), 'formats': formats,
                    'latex_compilation': 'source_only' if 'latex' in formats else 'not_requested',
                    'figure_specs': specs, 'files': [inventory[name] for name in sorted(inventory)]}
        write_new(stage, 'export.json', json_bytes(manifest))
        verify_bundle(stage, article, validation, revision)
        output.mkdir(exist_ok=False)
        try:
            for p in sorted(stage.rglob('*')):
                if p.is_file():
                    write_new(output, p.relative_to(stage).as_posix(), p.read_bytes())
            verify_bundle(output, article, validation, revision)
        except BaseException:
            shutil.rmtree(output)
            raise
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('revision', 'manuscript', 'validation', 'output'):
        parser.add_argument(name, type=Path)
    parser.add_argument('--format', dest='formats', choices=FORMATS, action='append')
    parser.add_argument('--figures', type=Path)
    parser.add_argument('--assets-root', type=Path)
    parser.add_argument('--template', type=Path)
    args = parser.parse_args()
    def read(path):
        return json.loads(path.read_text('utf-8-sig'))
    try:
        result = export_bundle(read(args.revision), read(args.manuscript), read(args.validation),
                               args.output, formats=args.formats or ['latex'],
                               figure_specs=read(args.figures) if args.figures else None,
                               assets_root=args.assets_root, template=args.template)
    except (ValueError, OSError, KeyError, TypeError, ImportError, RuntimeError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
