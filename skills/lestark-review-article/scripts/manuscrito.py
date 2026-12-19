"""Compile an author's synthesis to Einstein's article format and a citation ledger."""
import argparse
import json
from pathlib import Path
import re


def citation(source):
    if source.get('cita'):
        return source['cita'].strip()
    names = [a.strip().split(',')[0] for a in source['autores'].split(' and ')]
    name = ' & '.join(names) if len(names) <= 2 else names[0] + ' et al.'
    return name + ', ' + source['anio']


def reference(src):
    ref = src['referencia'].strip()
    link = src.get('url', '')
    if link.startswith(('https://', 'http://')) and link not in ref and 'doi.org/' not in ref:
        ref += ' ' + link
    return ref


def build(evidence, writing=None):
    if writing is None:
        if not evidence['simulado']:
            raise ValueError('Prepara la síntesis y el resumen con --redaccion antes de compilar.')
        writing = {'apartados': evidence['apartados'],
                   'resumen': evidence['alcance'] + ' ' + evidence['apartados'][0]['texto']}
    if not isinstance(writing.get('resumen'), str) or not writing['resumen'].strip():
        raise ValueError('Falta el resumen aprobado del borrador.')
    if not isinstance(writing.get('apartados'), list) or not writing['apartados']:
        raise ValueError('Falta la síntesis temática.')
    if not evidence['simulado'] and not (writing.get('tesis') or evidence.get('tesis')):
        raise ValueError('Define la tesis y su límite antes de redactar.')
    sources, rows = evidence['fuentes'], evidence['resultados']
    body, ledger, used = [], [], set()
    if writing.get('abstract'):
        if writing.get('titulo_en'):
            body.append({'tipo': 'etiqueta', 'texto': writing['titulo_en']})
        body.extend([{'tipo': 'etiqueta', 'texto': 'Abstract'},
                     {'tipo': 'resumen', 'texto': writing['abstract']}])
        if writing.get('keywords'):
            body.append({'tipo': 'claves', 'texto': 'Keywords   ' + ', '.join(writing['keywords'])})
    for s in writing['apartados']:
        ids = s['ids']
        if not isinstance(ids, list) or set(ids) - rows.keys():
            raise ValueError('Afirmación sin evidencia identificada.')
        if s.get('titulo'):
            level = s.get('nivel', 1)
            if level not in (1, 2, 3):
                raise ValueError('Nivel de encabezado inválido.')
            body.append({'tipo': 'h' + str(level), 'texto': s['titulo']})
        pids = sorted({rows[k]['publicacion'] for k in ids})
        cited = sorted(citation(sources[k]) for k in pids)
        used.update(pids)
        value = s['texto'].strip()
        if not value:
            raise ValueError('Falta el texto del apartado.')
        if cited:
            if s.get('citas_integradas'):
                if not all(k in value for k in cited):
                    raise ValueError('Las citas integradas no coinciden con las fuentes.')
            else:
                value = value.rstrip('.') + ' (' + '; '.join(cited) + ').'
        ledger.append({'bloque': len(body), 'ids': ids, 'publicaciones': pids,
                       'comparador': s.get('comparador'), 'objecion': s.get('objecion'),
                       'tipo': s.get('tipo', 'sintesis' if ids else 'contexto'),
                       'texto': value})
        body.append({'tipo': 'texto', 'texto': value})
        for display in s.get('elementos', []):
            if display.get('tipo') not in ('tabla', 'figura'):
                raise ValueError('Elemento no compatible con el artículo.')
            body.append(display)
    if not used:
        raise ValueError('Ninguna publicación respalda el texto.')
    order = sorted(used, key=lambda pid: (reference(sources[pid]).casefold(), pid))
    refs = [reference(sources[pid]) for pid in order]
    if len(set(refs)) != len(refs) or len({citation(sources[k]) for k in order}) != len(order):
        raise ValueError('Resuelve referencias duplicadas o desambigua las citas.')
    settings = {k: writing[k] for k in (
        'autores', 'afiliaciones', 'claves', 'contribuciones', 'highlights', 'resumen',
        'limites_revista', 'revista', 'conflictos_revista', 'estilos', 'etiquetas', 'orden', 'muestras'
    ) if k in writing}
    title = writing.get('titulo', evidence['titulo'])
    if evidence['simulado']:
        title = '[SIMULADO] ' + title
    return {**settings, 'titulo': title, 'cuerpo': body, 'referencias': refs,
            'editorial': {'revision_sha256': evidence['revision_sha256'], 'simulado': evidence['simulado'],
                          'tipo_revision': writing.get('tipo_revision', 'crítica'),
                          'tesis': writing.get('tesis') or evidence.get('tesis'),
                          'cribado': evidence['cribado'], 'afirmaciones': ledger,
                          'citas': {k: citation(sources[k]) for k in order},
                          'ids_referencias': order}}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mapa', type=Path)
    parser.add_argument('salida', type=Path)
    parser.add_argument('--redaccion', type=Path)
    args = parser.parse_args()
    try:
        draft = json.loads(args.redaccion.read_text('utf-8-sig')) if args.redaccion else None
        result = build(json.loads(args.mapa.read_text('utf-8-sig')), draft)
        with args.salida.open('x', encoding='utf-8') as out:
            json.dump(result, out, ensure_ascii=False, indent=2)
    except (KeyError, AttributeError, ValueError, TypeError, OSError) as exc:
        parser.error(str(exc))
