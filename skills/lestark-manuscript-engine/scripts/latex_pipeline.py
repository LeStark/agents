"""Create a traceable LaTeX bundle from the validated Einstein project.

Compilation is optional and only supported when Linux bubblewrap can enforce
filesystem, process and network isolation. It never executes user-provided TeX.
"""
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

SCRIPTS = Path(__file__).resolve().parent


def _module(name):
    path = SCRIPTS / (name + '.py')
    if path.is_symlink() or not path.is_file():
        raise ValueError('Missing or unsafe packaged helper: ' + name)
    spec = importlib.util.spec_from_file_location('_einstein_latex_' + name, path)
    if spec is None or spec.loader is None:
        raise ValueError('Cannot load packaged helper: ' + name)
    result = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = result
    spec.loader.exec_module(result)
    return result


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def _json(data):
    return (json.dumps(data, ensure_ascii=False, sort_keys=True, indent=2,
                       allow_nan=False) + '\n').encode('utf-8')


def _write(root, name, data):
    export = _module('export')
    export.write_new(root, name, data)


def _snapshot(project):
    engine = _module('engine')
    root = engine._root(project)
    # Validate every prior checkpoint while holding the same lock used by writers.
    with engine._lock(root):
        manifest, revision, earlier, approved = engine._load(root)
        if 'validate' not in earlier or 'refine' not in earlier:
            raise ValueError('A completed, passing validation checkpoint is required.')
        return revision, earlier['refine']['manuscript'], earlier['validate']


def prepare(project, output, assets_root=None):
    """Package source and PNG/JPEG assets bound to an already validated manuscript."""
    revision, article, validation = _snapshot(project)
    export = _module('export')
    export.gate(article, validation, revision)
    figures = export.figure_assets(article)
    hashes = export.expected_asset_hashes(article)
    if figures and assets_root is None:
        raise ValueError('A local assets directory is required for manuscript figures.')
    files = {}
    raw_assets = {}
    for source, destination in figures.items():
        content = export.image_bytes(export.file_in(Path(assets_root), source))
        if _sha(content) != hashes[source]:
            raise ValueError('A figure differs from the validated manuscript: ' + source)
        files[destination] = content
        raw_assets[source] = content
    export.verify_generated_assets(revision, article, raw_assets)
    files['manuscript.tex'] = export.latex_source(article)
    files['article.json'] = _json(article)
    manifest = {
        'version': 1, 'revision_sha256': export.digest(revision),
        'manuscript_sha256': export.digest(article),
        'validation_sha256': export.digest(validation),
        'compilation': 'not_run', 'files': {n: _sha(v) for n, v in sorted(files.items())},
        'limitations': ['Las referencias bibliográficas son texto verificado; '
                        'la revisión científica y visual sigue siendo necesaria.',
                        'Figuras vectoriales alternativas aún no están vinculadas '
                        'inequívocamente a la figura validada y no se sustituyen.'],
    }
    destination = Path(output)
    if destination.exists() or destination.is_symlink():
        raise ValueError('Choose a new output directory.')
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=destination.parent) as tmp:
        stage = Path(tmp) / 'stage'
        stage.mkdir()
        for name, content in files.items():
            _write(stage, name, content)
        _write(stage, 'provenance.json', _json(manifest))
        verify_bundle(stage)
        destination.mkdir()
        try:
            for file in sorted(stage.rglob('*')):
                if file.is_file():
                    _write(destination, file.relative_to(stage).as_posix(), file.read_bytes())
            verify_bundle(destination)
        except BaseException:
            shutil.rmtree(destination)
            raise
    return manifest


def verify_bundle(folder):
    """Rebuild all generated TeX from escaped data; reject any file not declared."""
    export = _module('export')
    root = Path(folder)
    meta_path = export.file_in(root, 'provenance.json')
    meta = json.loads(meta_path.read_text('utf-8'))
    if meta.get('version') != 1 or meta.get('compilation') != 'not_run':
        raise ValueError('Invalid LaTeX bundle manifest.')
    files = meta.get('files')
    if not isinstance(files, dict) or 'article.json' not in files or 'manuscript.tex' not in files:
        raise ValueError('Incomplete LaTeX bundle.')
    content = {name: export.file_in(root, name).read_bytes() for name in files}
    if any(_sha(value) != files[name] for name, value in content.items()):
        raise ValueError('LaTeX bundle integrity check failed.')
    actual = set()
    for file in root.rglob('*'):
        if file.is_symlink():
            raise ValueError('Symbolic links are forbidden in LaTeX bundle.')
        if file.is_file():
            actual.add(file.relative_to(root).as_posix())
    if actual != set(files) | {'provenance.json'}:
        raise ValueError('Unexpected or missing LaTeX bundle file.')
    article = json.loads(content['article.json'])
    if export.digest(article) != meta.get('manuscript_sha256'):
        raise ValueError('Manuscript fingerprint mismatch.')
    if article.get('editorial', {}).get('revision_sha256') != meta.get('revision_sha256'):
        raise ValueError('Evidence fingerprint mismatch.')
    if content['manuscript.tex'] != export.latex_source(article):
        raise ValueError('TeX is not the escaped, generated manuscript.')
    assets = export.figure_assets(article)
    hashes = export.expected_asset_hashes(article)
    if set(files) != {'article.json', 'manuscript.tex'} | set(assets.values()):
        raise ValueError('Figure inventory differs from manuscript.')
    for source, path in assets.items():
        export.image_bytes(export.file_in(root, path))
        if _sha(content[path]) != hashes[source]:
            raise ValueError('Figure does not match the approved manuscript.')
    return meta


def _sandbox_command(bundle, scratch):
    bwrap = shutil.which('bwrap')
    compiler = '/usr/bin/pdflatex'
    if sys.platform != 'linux' or not bwrap or not Path(compiler).is_file():
        raise RuntimeError('Compilation needs Linux bubblewrap and /usr/bin/pdflatex; source bundle retained.')
    cmd = [bwrap, '--die-with-parent', '--unshare-all', '--new-session',
           '--ro-bind', '/usr', '/usr']
    for path in ('/lib', '/lib64', '/etc/texmf', '/var/lib/texmf'):
        if Path(path).exists():
            cmd += ['--ro-bind', path, path]
    cmd += ['--proc', '/proc', '--dev', '/dev', '--tmpfs', '/tmp',
            '--ro-bind', str(bundle.resolve()), '/source', '--bind', str(scratch.resolve()), '/out',
            '--clearenv', '--setenv', 'PATH', '/usr/bin:/bin', '--setenv', 'HOME', '/tmp',
            '--setenv', 'TEXMFVAR', '/tmp/texmf-var', '--setenv', 'openin_any', 'p',
            '--setenv', 'openout_any', 'p', '--chdir', '/source', compiler,
            '-no-shell-escape', '-halt-on-error', '-interaction=nonstopmode',
            '-output-directory=/out', 'manuscript.tex']
    return cmd


def _verify_pdf(pdf_path, article):
    """Verify substantive text and embedded images; visual inspection remains required."""
    import re
    import unicodedata
    try:
        from pypdf import PdfReader
    except ImportError as exc:
        raise RuntimeError('PDF verification requires pypdf; source bundle retained.') from exc
    reader = PdfReader(str(pdf_path))
    if reader.is_encrypted or not reader.pages:
        raise ValueError('Empty or encrypted PDF.')
    def normalized(value):
        value = unicodedata.normalize('NFKD', str(value)).casefold()
        value = value.translate(str.maketrans({'−': '-', '–': '-', '—': '-'}))
        # Preserve punctuation that carries quantitative meaning, while
        # tolerating line wraps, typographic punctuation and word hyphenation.
        value = re.sub(r'(?<=\d)\s+(?=\d)', '§', value)
        chars = []
        for i, char in enumerate(value):
            if char.isalnum() or char == '§':
                chars.append(char)
            elif char in '.,' and i and i+1 < len(value) and value[i-1].isdigit() and value[i+1].isdigit():
                chars.append(char)
            elif char in '+-<>≤≥=' and re.match(r'\s*\d', value[i+1:]):
                chars.append(char)
            elif char == '%' and re.search(r'\d\s*$', value[:i]):
                chars.append(char)
        return ''.join(chars)

    pages = [page.extract_text() or '' for page in reader.pages]
    content = normalized(' '.join(pages))
    if not content:
        raise ValueError('PDF has no readable text.')
    # Only a terminal line equal to the actual page number is a candidate
    # footer; an internal line of digits could instead be a table cell.
    no_footers = []
    for number, page in enumerate(pages, 1):
        no_footers.append(re.sub(r'(?:^|\n)[ \t]*' + str(number) + r'[ \t]*(?:\n[ \t]*)*\Z',
                                 '', page))
    without_footers = normalized(' '.join(no_footers))
    cleaned = without_footers
    figures = 0
    expected = [article.get(key) for key in
                ('titulo', 'autores', 'afiliaciones', 'resumen', 'contribuciones')]
    expected.extend(article.get('claves') or [])
    expected.extend(article.get('highlights') or [])
    expected.extend(article.get('referencias') or [])
    for block in article.get('cuerpo', []):
        if isinstance(block, str):
            expected.append(block)
            continue
        kind = block.get('tipo')
        if kind == 'figura':
            figures += 1
            body = normalized(block['leyenda'])
            prefix = r'(?:figure\d+)?'
        elif kind == 'tabla':
            # The emitted non-breaking tabular has a single, ordered caption
            # and row-major body. Checking the complete sequence (rather than
            # each cell anywhere in the PDF) catches short or swapped values.
            body = normalized(' '.join([str(block['titulo'])] + [
                str(cell) for row in block['filas'] for cell in row
                if cell is not None and str(cell).strip()]))
            prefix = r'(?:table\d+)?'
        else:
            expected.append(block.get('texto'))
            continue
        if not body or (body not in content and body not in without_footers):
            raise ValueError('PDF text or table differs from validated manuscript.')
        # Remove known floats only for matching paragraphs interrupted by
        # float placement. Captions and tables were checked before removal.
        cleaned = re.sub(prefix + re.escape(body), '', cleaned, count=1)
    for value in expected:
        if value is None:
            continue
        probe = normalized(value)
        if probe and probe not in content and probe not in without_footers and probe not in cleaned:
            raise ValueError('PDF text or table differs from validated manuscript.')
    if figures and sum(len(page.images) for page in reader.pages) < figures:
        raise ValueError('Compiled PDF is missing figure images.')
    return len(reader.pages)


def compile_sandbox(folder, output):
    """Compile generated input in an isolated sandbox; preserve sources on failure."""
    bundle = Path(folder)
    verify_bundle(bundle)
    target = Path(output)
    if target.exists() or target.is_symlink() or target.suffix.lower() != '.pdf':
        raise ValueError('Choose a new PDF output path.')
    if target.absolute().is_relative_to(bundle.absolute()):
        raise ValueError('Choose a PDF destination outside the source bundle.')
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        private = Path(tmp)
        source = private / 'source'
        shutil.copytree(bundle, source, symlinks=True)
        verify_bundle(source)
        scratch = private / 'output'
        scratch.mkdir()
        command = _sandbox_command(source, scratch)
        for _ in range(2):
            try:
                run = subprocess.run(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                     stderr=subprocess.STDOUT, timeout=90, check=False)
            except (OSError, subprocess.TimeoutExpired) as exc:
                raise RuntimeError('Compilation sandbox failed; source bundle retained.') from exc
            if run.returncode != 0:
                message = run.stdout.decode('utf-8', errors='replace')[-3000:]
                raise RuntimeError('Compilation sandbox failed; source bundle retained.\n' + message)
        pdf = scratch / 'manuscript.pdf'
        if not pdf.is_file() or not pdf.read_bytes().startswith(b'%PDF-'):
            raise RuntimeError('Compiler produced no valid PDF; source bundle retained.')
        article = json.loads((source / 'article.json').read_text('utf-8'))
        pages = _verify_pdf(pdf, article)
        # Never overwrite an existing artifact, including across concurrent calls.
        with target.open('xb') as out:
            out.write(pdf.read_bytes())
    return {'path': str(target), 'sha256': _sha(target.read_bytes()), 'sandbox': 'bubblewrap-linux',
            'pages': pages, 'visual_review': 'pending'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='action', required=True)
    p = sub.add_parser('prepare')
    p.add_argument('project', type=Path)
    p.add_argument('output', type=Path)
    p.add_argument('--assets-root', type=Path)
    p = sub.add_parser('verify')
    p.add_argument('bundle', type=Path)
    p = sub.add_parser('compile')
    p.add_argument('bundle', type=Path)
    p.add_argument('output', type=Path)
    args = parser.parse_args()
    try:
        if args.action == 'prepare':
            result = prepare(args.project, args.output, args.assets_root)
        elif args.action == 'verify':
            result = verify_bundle(args.bundle)
        else:
            result = compile_sandbox(args.bundle, args.output)
        print(json.dumps(result, ensure_ascii=False, indent=2))
    except (ValueError, TypeError, KeyError, AttributeError, OSError, RuntimeError) as exc:
        parser.error(str(exc))


if __name__ == '__main__':
    main()
