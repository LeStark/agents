"""Render a structured manuscript. No account, model, or network access."""
import argparse
from copy import deepcopy
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from docx import Document
from docx.enum.style import WD_STYLE_TYPE
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.opc.constants import RELATIONSHIP_TYPE as RT
from docx.shared import Inches, Pt, RGBColor

DEFAULT = 'Research Article template and guidance.docx'
VERSION = '4.0.0'
ROLES = {
    'titulo': 'Title', 'autores': 'Normal', 'afiliaciones': 'Normal',
    'etiqueta': 'Heading 1', 'resumen': 'Normal', 'claves': 'Normal',
    'h1': 'Heading 1', 'h2': 'Heading 2', 'h3': 'Heading 3', 'texto': 'Normal',
    'leyenda': 'Caption', 'referencia': 'Normal', 'celda': 'Normal',
}
ORDER = ['titulo', 'autores', 'afiliaciones', 'resumen', 'claves', 'cuerpo', 'referencias']


def field(name, **attributes):
    node = OxmlElement('w:' + name)
    for key, val in attributes.items():
        node.set(qn('w:' + key), str(val))
    return node


def default_document():
    """Original styles based on the manuscript section of the reference guide."""
    doc = Document()
    section = doc.sections[0]
    section.page_width, section.page_height = Inches(8.5), Inches(11)
    section.left_margin = section.right_margin = Inches(1)
    section.top_margin = section.bottom_margin = Inches(1)
    section.footer_distance = section.header_distance = Inches(.5)
    props = section._sectPr
    props.insert_element_before(field('lnNumType', countBy=1, restart='continuous'),
                                'w:cols', 'w:docGrid')
    roles = {}
    for role, base in ROLES.items():
        style = doc.styles.add_style('Einstein ' + role, WD_STYLE_TYPE.PARAGRAPH)
        roles[role] = style.name
        # Do not inherit the stock Word title rule, theme fonts or heading spacing.
        style.base_style = doc.styles['Normal']
        if role in ('h1', 'h2', 'h3'):
            style.element.get_or_add_pPr().append(field('outlineLvl', val=int(role[-1])-1))
        style.font.name = 'Times New Roman'
        style.font.size = Pt(14 if role in ('titulo', 'h1') else 12)
        style.font.bold = role in ('titulo', 'etiqueta', 'h1', 'h2', 'h3')
        style.font.italic = False
        style.font.color.rgb = RGBColor.from_string('000000')
        pf = style.paragraph_format
        pf.line_spacing = 2.0
        pf.space_before = pf.space_after = Pt(0)
        pf.keep_with_next = role in ('titulo', 'etiqueta', 'h1', 'h2', 'h3')
        if role in ('texto', 'resumen'):
            pf.first_line_indent = Inches(.5)
        if role in ('titulo', 'autores'):
            pf.alignment = 1
        if role == 'referencia':
            pf.left_indent, pf.first_line_indent = Inches(.5), Inches(-.5)
            pf.keep_together = True
        if role == 'celda':
            style.font.size = Pt(10.5)
    return doc, roles


def read_template(raw, filename):
    """Read layout only. Never pass the supplied package or its relations to Office."""
    if filename.suffix.lower() != '.docx':
        raise ValueError('Se requiere una plantilla Word DOCX.')
    with ZipFile(BytesIO(raw)) as z:
        if len(z.infolist()) > 2000 or sum(i.file_size for i in z.infolist()) > 100_000_000:
            raise ValueError('Plantilla demasiado grande.')
        if any(n.lower().endswith('vbaproject.bin') for n in z.namelist()):
            raise ValueError('La plantilla contiene macros.')
        for n in z.namelist():
            if n.endswith(('.xml', '.rels')) and b'<!DOCTYPE' in z.read(n):
                raise ValueError('No se admiten declaraciones DTD.')
    template = Document(BytesIO(raw))
    if not template.sections:
        raise ValueError('Falta la configuración de página.')
    return template


def custom_document(path, mapping, examples, explicit_order):
    """Build a clean document with the template styles, theme, layout and role order."""
    try:
        raw = path.read_bytes()
        template = read_template(raw, path)
        doc = Document()
        src, dst = template.styles.element, doc.styles.element
        dst[:] = [deepcopy(c) for c in src]
        for suffix in ('theme', 'numbering'):
            def part(d):
                return next((r.target_part for r in d.part.rels.values()
                             if not r.is_external and r.reltype.endswith('/' + suffix)), None)
            old, new = part(template), part(doc)
            if old is not None and new is not None:
                if suffix == 'theme':
                    new._blob = old.blob
                else:
                    if old.element.xpath('.//w:numPicBullet'):
                        raise ValueError('Se requieren viñetas de imagen externas.')
                    new.element[:] = [deepcopy(e) for e in old.element]
        blocks, samples = [], {}
        for p in template.paragraphs:
            marker = re.fullmatch(r'\{\{([a-z0-9]+)\}\}', p.text.strip())
            if marker:
                role = marker[1]
                if role not in ORDER and role not in ROLES:
                    raise ValueError('Marcador desconocido: ' + role)
                if role in samples:
                    raise ValueError('Marcador duplicado: ' + role)
                samples[role] = p
                if role in ORDER:
                    blocks.append(role)
        # A guide can place the actual manuscript between two ancillary sections.
        layouts = [s._sectPr for s in template.sections]
        layout = next((s for s in layouts if s.find(qn('w:lnNumType')) is not None), layouts[0])
        sect = doc.sections[0]._sectPr
        allowed = {'pgSz', 'pgMar', 'lnNumType', 'cols', 'pgBorders',
                   'textDirection', 'vAlign', 'docGrid', 'pgNumType'}
        sect[:] = [deepcopy(n) for n in layout if n.tag in {qn('w:'+x) for x in allowed}]
        warnings = []
        if len(layouts) > 1:
            warnings.append('Varias secciones. Se tomó la disposición principal para el artículo.')
        if template._element.xpath('//w:headerReference|//w:footerReference'):
            warnings.append('Se excluyeron encabezados y pies de ejemplo. Revisar membretes.')
        roles = {k: v if v in doc.styles else 'Normal' for k, v in ROLES.items()}
        if not isinstance(mapping, dict) or set(mapping) - set(ROLES) - {'tabla'}:
            raise ValueError('Mapa de estilos inválido.')
        for role, style in mapping.items():
            expected = WD_STYLE_TYPE.TABLE if role == 'tabla' else WD_STYLE_TYPE.PARAGRAPH
            if style not in doc.styles or doc.styles[style].type != expected:
                raise ValueError('Estilo incorrecto o ausente: ' + str(style))
            roles[role] = style
        for role, index in examples.items():
            if role not in ROLES or type(index) is not int or not 1 <= index <= len(template.paragraphs):
                raise ValueError('Verifica el párrafo de muestra para ' + role)
            samples[role] = template.paragraphs[index - 1]
        if explicit_order:
            if (not isinstance(explicit_order, list) or len(set(explicit_order)) != len(explicit_order)
                    or set(explicit_order) - set(ORDER)):
                raise ValueError('Orden de bloques inválido.')
            if blocks and explicit_order != blocks:
                raise ValueError('El orden contradice los marcadores de la plantilla.')
            blocks = explicit_order
        if blocks and ('titulo' not in blocks or 'cuerpo' not in blocks):
            raise ValueError('Indica al menos {{titulo}} y {{cuerpo}} para ordenar bloques.')
        if not blocks:
            warnings.append('Sin marcadores de orden. Se usó la estructura del manuscrito.')
        return doc, roles, blocks or ORDER, samples, {
            'origen': 'usuario', 'nombre': path.name, 'sha256': sha256(raw).hexdigest(),
            'advertencias': warnings}
    except Exception as exc:
        raise ValueError(f'Plantilla incompatible ({exc}). Sustitúyela o selecciona '
                         '--predeterminada de forma explícita.') from exc


def paragraph(doc, roles, samples, key, value, cell=None):
    if not isinstance(value, str) or not value.strip():
        raise ValueError('Falta texto para ' + key)
    p = cell.paragraphs[0] if cell is not None else doc.add_paragraph()
    sample = samples.get(key)
    if sample is None and key == 'texto':
        sample = samples.get('cuerpo')
    p.style = roles[key]
    run = p.add_run()
    if sample is not None:
        # Only copy formatting, including direct formatting of a sample marker.
        p.style = sample.style.name
        for elem, original in [(p._p, sample._p.pPr),
                               (run._r, sample.runs[0]._r.rPr if sample.runs else None)]:
            if original is None:
                continue
            props = deepcopy(original)
            for bad in props.xpath('.//w:sectPr|.//w:pPrChange|.//w:rPrChange'):
                bad.getparent().remove(bad)
            prev = elem.find(props.tag)
            if prev is not None:
                elem.remove(prev)
            elem.insert(0, props)
    # Keep reference URLs clickable without importing any fields from the guide.
    match = re.search(r'https?://\S+$', value) if key == 'referencia' else None
    text = value[:match.start()] if match else value
    pieces = re.split(r'(\*[^*\n]+\*)', text) if key == 'referencia' else [text]
    run.text = pieces[0]
    for k, part in enumerate(pieces[1:], 1):
        new = deepcopy(run._r)
        new.text = part[1:-1] if k % 2 else part
        if k % 2:
            new.get_or_add_rPr().append(field('i'))
        p._p.append(new)
    if match:
        url = match.group()
        link = OxmlElement('w:hyperlink')
        link.set(qn('r:id'), p.part.relate_to(url, RT.HYPERLINK, is_external=True))
        link_run = deepcopy(run._r)
        link_run.text = url
        link.append(link_run)
        p._p.append(link)
    return p


def draw_body(doc, add, data, base, roles, is_default):
    counts = [0, 0, 0]
    for block in data['cuerpo']:
        if isinstance(block, str):
            add('texto', block)
            continue
        if not isinstance(block, dict):
            raise ValueError('Bloque inválido.')
        kind = block.get('tipo')
        if kind in ('etiqueta', 'resumen', 'claves', 'leyenda', 'texto'):
            add(kind, block['texto'])
        elif kind in ('h1', 'h2', 'h3'):
            title = block['texto']
            if is_default:
                level = int(kind[1])
                counts[level-1] += 1
                counts[level:] = [0] * (3-level)
                if 0 in counts[:level]:
                    raise ValueError('Hay un salto de nivel en las secciones.')
                if not re.match(r'^\d+(\.\d+)*[.)]?\s', title):
                    title = '.'.join(map(str, counts[:level])) + '. ' + title
            add(kind, title).paragraph_format.keep_with_next = True
        elif kind == 'tabla':
            rows = block['filas']
            if (not rows or not rows[0] or any(not isinstance(row, list) or
                    len(row) != len(rows[0]) for row in rows)):
                raise ValueError('La tabla debe ser rectangular.')
            add('leyenda', block['titulo']).paragraph_format.keep_with_next = True
            table = doc.add_table(rows=0, cols=len(rows[0]))
            if 'tabla' in roles:
                table.style = roles['tabla']
            elif 'Table Grid' in doc.styles:
                table.style = 'Table Grid'
            for i, row in enumerate(rows):
                tr = table.add_row()
                tr._tr.get_or_add_trPr().append(field('cantSplit'))
                if not i:
                    tr._tr.get_or_add_trPr().append(field('tblHeader'))
                for cell, val in zip(tr.cells, row):
                    par = add('celda', str(val), cell)
                    if is_default and i == 0:
                        par.runs[0].bold = True
                        par.paragraph_format.keep_with_next = True
                        cell._tc.get_or_add_tcPr().append(field('shd', fill='E6EDF0'))
        elif kind == 'figura':
            path = (base / block['archivo']).resolve()
            if not path.is_relative_to(base) or path.suffix.lower() not in ('.png','.jpg','.jpeg'):
                raise ValueError('Usa imágenes PNG o JPEG en la carpeta del manuscrito.')
            section = doc.sections[0]
            width = section.page_width - section.left_margin - section.right_margin
            cols = section._sectPr.find(qn('w:cols'))
            if cols is not None:
                count = int(cols.get(qn('w:num'), '1'))
                width = (width - (count-1)*int(cols.get(qn('w:space'), '720'))*635)//count
            doc.add_picture(str(path), width=int(width))
            doc.paragraphs[-1].paragraph_format.keep_with_next = True
            add('leyenda', block['leyenda'])
        else:
            raise ValueError('Tipo de bloque sin correspondencia: ' + str(kind))


def compose(data, base, template=None):
    if not isinstance(data, dict) or not data.get('titulo') or not data.get('cuerpo'):
        raise ValueError('Se necesitan titulo y cuerpo del artículo.')
    if not isinstance(data['cuerpo'], list):
        raise ValueError('cuerpo debe ser una lista de párrafos y bloques.')
    abstracts = [b['texto'] for b in data['cuerpo']
                 if isinstance(b, dict) and b.get('tipo') == 'resumen']
    if any(re.search(r'\{\{[\w-]+\}\}', t) for t in [
            data['titulo'], data.get('resumen', ''), *abstracts,
            *[b if isinstance(b, str) else b.get('texto', '') for b in data['cuerpo']]]):
        raise ValueError('Quedan marcadores de plantilla en el texto del artículo.')
    for name in ('claves', 'referencias', 'highlights'):
        values = data.get(name, [])
        if not isinstance(values, list) or not all(isinstance(s, str) and s.strip() for s in values):
            raise ValueError(name + ' debe ser una lista de textos.')
    if template is None:
        doc, roles = default_document()
        order, samples = ORDER, {}
        meta = {'origen': 'predeterminada', 'nombre': DEFAULT, 'version': VERSION,
                'advertencias': []}
        if not data.get('resumen') or any(len(t.split()) > 400 for t in [data['resumen'], *abstracts]):
            raise ValueError('El formato predeterminado requiere un resumen de hasta 400 palabras.')
        if len(data.get('claves', [])) > 6:
            raise ValueError('El formato predeterminado admite hasta seis palabras clave.')
        bullets = data.get('highlights', [])
        if bullets and (not 3 <= len(bullets) <= 5 or any(len(s) > 85 for s in bullets)):
            raise ValueError('Se requieren 3 a 5 highlights de hasta 85 caracteres cada uno.')
    else:
        doc, roles, order, samples, meta = custom_document(
            template, data.get('estilos', {}), data.get('muestras', {}), data.get('orden'))
    omitted = [k for k in ORDER if data.get(k) and k not in order]
    if omitted:
        raise ValueError('Faltan marcadores en la plantilla: ' + ', '.join(omitted) +
                         '. Completa la plantilla o elige --predeterminada.')
    meta['orden'] = order
    meta['conflictos_revista'] = deepcopy(data.get('conflictos_revista', []))
    if not isinstance(meta['conflictos_revista'], list):
        raise ValueError('conflictos_revista debe ser una lista.')
    if not data.get('revista'):
        meta['advertencias'].append('Revista sin especificar. Conformidad editorial pendiente.')
    guide = data.get('limites_revista', {})
    limit = guide.get('abstract', guide.get('resumen'))
    if limit is not None and any(len(t.split()) > int(limit) for t in abstracts):
        meta['conflictos_revista'].append('Abstract adicional por encima del límite editorial.')
    if data.get('editorial'):
        meta['revision_sha256'] = data['editorial'].get('revision_sha256')
        meta['cribado'] = data['editorial'].get('cribado')
    meta['conteos'] = {'palabras_resumen': len(data.get('resumen','').split()),
                       'palabras_abstracts': [len(t.split()) for t in abstracts],
                       'referencias': len(data.get('referencias', []))}
    for key, count in [('resumen', len(data.get('resumen', '').split())),
                       ('claves', len(data.get('claves', [])))]:
        if key in guide and count > int(guide[key]):
            meta['conflictos_revista'].append(f'{key}: {count} supera el límite {guide[key]}')
    def add(key, text, cell=None):
        return paragraph(doc, roles, samples, key, text, cell)
    en = data.get('idioma') == 'en'
    labels = {'resumen': 'Abstract' if en else 'Resumen',
              'claves': 'Keywords' if en else 'Palabras clave',
              'referencias': 'References' if en else 'Referencias'}
    labels.update(data.get('etiquetas', {}))
    for key in order:
        value = data.get(key)
        if not value:
            continue
        if key == 'cuerpo':
            draw_body(doc, add, data, base, roles, template is None)
        elif key == 'claves':
            add(key, (labels[key] + '   ' if labels[key] else '') + ', '.join(value))
        elif key in ('resumen', 'referencias'):
            if labels[key]:
                add('etiqueta', labels[key]).paragraph_format.keep_with_next = True
            if key == 'referencias':
                for ref in value:
                    add('referencia', ref)
            else:
                add('resumen', value)
        else:
            add(key, value)
    page = doc.sections[0].footer.paragraphs[0]
    page.alignment = 1
    page._p.append(field('fldSimple', instr='PAGE'))
    doc.core_properties.title = data['titulo'][:255]
    doc.core_properties.author = ''
    return doc, meta


def to_pdf(source):
    paths = [shutil.which('soffice'), shutil.which('libreoffice'),
             str(Path(os.getenv('ProgramFiles', 'C:/Program Files')) /
                 'LibreOffice/program/soffice.com') if os.name == 'nt' else None,
             '/Applications/LibreOffice.app/Contents/MacOS/soffice']
    binary = next((s for s in paths if s and Path(s).is_file()), None)
    if not binary:
        raise ValueError('El PDF requiere LibreOffice. Usa --solo-docx para generar solo Word.')
    with TemporaryDirectory() as tmp:
        subprocess.run([binary, '-env:UserInstallation=' + Path(tmp).resolve().as_uri(),
                        '--headless', '--convert-to', 'pdf', '--outdir', str(source.parent),
                        str(source)], check=True, timeout=150, capture_output=True,
                       creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    pdf = source.with_suffix('.pdf')
    if not pdf.is_file() or not pdf.read_bytes().startswith(b'%PDF-'):
        raise ValueError('LibreOffice no produjo un PDF válido.')


def render(input_file, output, template=None, pdf=True):
    if output.exists() or output.is_symlink():
        raise ValueError('Usa una carpeta de salida nueva.')
    source = input_file.read_bytes()
    data = json.loads(source.decode('utf-8-sig'))
    doc, meta = compose(data, input_file.resolve().parent, template)
    meta['entrada_sha256'] = sha256(source).hexdigest()
    meta['motor'] = VERSION
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent.resolve()) as tmp:
        work = Path(tmp) / 'out'
        work.mkdir()
        article = work / 'Articulo.docx'
        doc.save(article)
        reopened = Document(article)
        if ([p.text for p in reopened.paragraphs] != [p.text for p in doc.paragraphs]
                or len(reopened.tables) != len(doc.tables)
                or len(reopened.inline_shapes) != len(doc.inline_shapes)):
            raise ValueError('El archivo Word perdió contenido al guardarse.')
        if pdf:
            to_pdf(article)
            from pypdf import PdfReader
            from pypdf.errors import PdfReadError
            try:
                pages = PdfReader(BytesIO(article.with_suffix('.pdf').read_bytes())).pages
                if not pages or not any((p.extract_text() or '').strip() for p in pages):
                    raise ValueError('No se pudo verificar texto en el PDF.')
                meta['conteos']['paginas_pdf'] = len(pages)
            except PdfReadError as exc:
                raise ValueError('El PDF no se pudo abrir tras la conversión.') from exc
        for name, key in [('Highlights', 'highlights'), ('Author Statement', 'contribuciones')]:
            if data.get(key):
                extra = Document()
                extra.add_heading(name, 0)
                if key == 'highlights':
                    for line in data[key]:
                        extra.add_paragraph(line, 'List Bullet')
                else:
                    if not isinstance(data[key], str):
                        raise ValueError('contribuciones debe contener el texto confirmado.')
                    extra.add_paragraph(data[key])
                extra.save(work / (name + '.docx'))
        meta['salidas'] = {p.name: sha256(p.read_bytes()).hexdigest() for p in sorted(work.iterdir())}
        (work / 'formato.json').write_text(json.dumps(meta, indent=2, ensure_ascii=False),
                                           encoding='utf-8')
        work.rename(output)
    return meta


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('manuscrito', type=Path)
    parser.add_argument('salida', type=Path)
    choice = parser.add_mutually_exclusive_group()
    choice.add_argument('--plantilla', type=Path)
    choice.add_argument('--predeterminada', action='store_true')
    parser.add_argument('--solo-docx', action='store_true')
    args = parser.parse_args()
    try:
        result = render(args.manuscrito, args.salida, args.plantilla, not args.solo_docx)
    except (ValueError, OSError, TypeError, KeyError, subprocess.SubprocessError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == '__main__':
    main()
