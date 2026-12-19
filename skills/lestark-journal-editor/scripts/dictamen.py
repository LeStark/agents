"""Check a manuscript and two independent review records without judging truth."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
import unicodedata


def digest(data):
    return sha256(json.dumps(data, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def normalize(text):
    return ' '.join(unicodedata.normalize('NFKC', text).replace('−', '-').split())


def signature(text):
    """Keep direction, uncertainty, units and denominator. Compare ES/EN decimal forms."""
    s = normalize(text)
    s = re.sub(r'\b(?:VS|SV)\b', 'VS', s)
    s = re.sub(r'\b(?:days?|días?)\b', 'd', s, flags=re.I)
    s = re.sub(r'\b(?:COD|DQO)\b', 'COD', s)
    s = re.sub(r'(?<=\d),(?=\d)', '.', s)
    units = r'(?:[mμu]?g|kg|N?m?L|m[23]|Pa|kPa|°C|K|d|h|%|CH4|VS|COD)'
    pattern = (r'(?<!\w)([<>≤≥±+\-]?\s*\d+(?:\.\d+)?(?:\s*±\s*\d+(?:\.\d+)?)?'
               rf'(?:\s*(?:/|·)?\s*{units}(?![a-zA-Z]))*)')
    return Counter(re.sub(r'\s+', '', m[1]) for m in re.finditer(pattern, s))


def display(data):
    return {k: data.get(k) for k in ('titulo', 'resumen', 'cuerpo', 'referencias',
                                     'highlights', 'claves', 'autores', 'afiliaciones', 'contribuciones')}


def check_citations(revision, article, errors, pending):
    meta = article['editorial']
    rows = {row['id']: row for row in revision['resultados']}
    src = revision['fuentes']
    seen, blocks = set(), set()
    for claim in meta['afirmaciones']:
        i = claim['bloque']
        ids = claim['ids']
        if i in blocks or not 0 <= i < len(article['cuerpo']) or set(ids) - rows.keys():
            errors.append(f'Vínculo inválido en el bloque {i}.')
            continue
        blocks.add(i)
        block = article['cuerpo'][i]
        if not isinstance(block, dict) or block.get('texto') != claim['texto']:
            errors.append(f'El bloque {i} cambió sin actualizar el registro.')
            continue
        pids = {rows[r]['publicacion'] for r in ids}
        if pids != set(claim['publicaciones']) or pids - src.keys():
            errors.append(f'Fuente inexistente o cambiada en el bloque {i}.')
            continue
        for pid in pids:
            cited = meta['citas'].get(pid)
            source = src[pid]
            if not cited or cited not in claim['texto'] or (source.get('cita') and source['cita'] != cited):
                errors.append(f'Cita ausente o modificada: {pid}, bloque {i}.')
            if not source.get('cita') and cited and not cited.endswith(', ' + source['anio']):
                errors.append(f'Año de cita incompatible en {pid}.')
        if not ids and claim['tipo'] != 'contexto':
            errors.append(f'Faltan fuentes en el bloque {i}.')
        if any(rows[k]['localizador'].strip().upper() in ('NR', 'NV') for k in ids):
            pending.append(f'Comprobar localizador en el bloque {i}.')
        if claim['tipo'] == 'contraste' and not claim.get('comparador'):
            errors.append(f'Falta comparador en el bloque {i}.')
        seen.update(pids)
    if any((isinstance(b, str) or b.get('tipo') == 'texto') and i not in blocks
           for i, b in enumerate(article['cuerpo'])):
        errors.append('Hay párrafos fuera del registro de afirmaciones.')
    order = meta['ids_referencias']
    if (not seen or seen != set(order) or len(order) != len(seen)
            or set(meta['citas']) != seen or len(order) != len(article['referencias'])):
        errors.append('Citas huérfanas o referencias sin uso.')
    for pid, ref in zip(order, article['referencias']):
        if pid not in src:
            errors.append('Publicación no registrada: ' + pid)
            continue
        original = src[pid]['referencia'].strip()
        url = src[pid].get('url', '')
        if url.startswith(('http://', 'https://')) and url not in original and 'doi.org/' not in original:
            original += ' ' + url
        if original != ref:
            errors.append(f'Referencia modificada o inventada: {pid}.')


def assess(revision, article, reviews=None, previous=None, responses=None):
    errors, pending, notes = [], [], []
    meta = article['editorial']
    fingerprint = digest(article)
    if meta['revision_sha256'] != digest(revision):
        errors.append('La matriz cambió. Recompilar y revisar el manuscrito.')
    if bool(revision.get('simulado')) or meta.get('simulado'):
        pending.append('Simulación. No usar como evidencia real.')
    if not meta.get('tesis'):
        pending.append('Falta la contribución principal con límites.')
    check_citations(revision, article, errors, pending)
    screening = meta['cribado']
    if (screening['estado'] != 'cerrado declarado' or revision.get('pendientes') != 0):
        notes.append('Cribado incompleto o sin cierre declarado. Verificar límites explícitos.')
        body = ' '.join(b.get('texto', '') if isinstance(b, dict) else b for b in article['cuerpo'])
        if not re.search(r'pendiente|incomplet|sin decisi[oó]n|no se complet|pending', body, re.I):
            pending.append('Explicar la cobertura pendiente en el cuerpo.')
        if re.search(r'exhaustiv|sistem[áa]tica|systematic', meta['tipo_revision'], re.I):
            errors.append('No presentar una búsqueda abierta como revisión sistemática completa.')
    es = article.get('resumen', '')
    en = [b['texto'] for b in article['cuerpo'] if isinstance(b, dict) and b.get('tipo') == 'resumen']
    if not es or len(en) != 1:
        pending.append('Se necesita un resumen ES y un abstract EN para el cotejo.')
    elif signature(es) != signature(en[0]):
        errors.append('Resumen y abstract difieren en cifras, signo, dispersión o unidades.')
    if es:
        sentences = re.split(r'(?<!\d)[.!?]\s+|(?<=\d)\.\s+(?=[A-ZÁÉÍÓÚ])', es)
        if sum(bool(re.search(r'\b(?:artículos|tesis|registros|publicaciones|documentos)\b', s, re.I))
               for s in sentences[:3]) >= 2:
            pending.append('El resumen abre con recuentos documentales. Revisar el aporte.')
    for key, size in [('resumen', max(len(es.split()), len(en[0].split()) if en else 0)),
                      ('claves', len(article.get('claves', [])))]:
        cap = article.get('limites_revista', {}).get(key)
        if cap is not None and size > int(cap):
            errors.append('Límite editorial excedido: ' + key)
    if article.get('conflictos_revista'):
        pending.append('Resolver las discrepancias con la revista.')
    changes = []
    if previous is not None:
        if previous['editorial']['revision_sha256'] != meta['revision_sha256']:
            errors.append('La revisión previa parte de otra matriz.')
        for key, value in display(article).items():
            before = previous.get(key)
            if before != value:
                changes.append(key)
                if signature(json.dumps(before, ensure_ascii=False)) != signature(json.dumps(value, ensure_ascii=False)):
                    errors.append('Cambio cuantitativo frente a la versión anterior: ' + key)
                if key in ('autores', 'afiliaciones', 'contribuciones', 'referencias'):
                    errors.append('Cambio documental que exige nueva validación: ' + key)
        def trail(m):
            return [(c['ids'], c.get('comparador'), c['tipo']) for c in m['afirmaciones']]
        if trail(previous['editorial']) != trail(meta):
            errors.append('Cambió el vínculo, el comparador o el tipo de afirmación.')
        if changes:
            notes.append('Revisar también cambios de sentido sin cifras. Se requieren dictámenes actuales.')

    reviews = reviews or {}
    responses = responses or []
    decisions = {r['id']: r for r in responses}
    if len(decisions) != len(responses):
        errors.append('Resolución editorial duplicada.')
    issues, evaluators, modes = [], set(), set()
    majors = 0
    for role in ('metodo', 'estilo'):
        record = reviews.get(role)
        if record is None:
            pending.append('Falta dictamen de ' + role)
            continue
        if (record.get('rol') != role or record.get('manuscrito_sha256') != fingerprint
                or not record.get('evaluador') or not record.get('conclusion')
                or record.get('modo') not in ('subagente', 'secuencial', 'humano')
                or not isinstance(record.get('objeciones'), list)):
            errors.append('Dictamen incompleto o de otra versión: ' + role)
            continue
        evaluators.add(record['evaluador'])
        modes.add(record['modo'])
        for issue in record['objeciones']:
            oid = issue['id']
            if (not all(isinstance(issue.get(k), str) and issue[k].strip()
                        for k in ('id', 'ubicacion', 'evidencia', 'correccion'))
                    or issue.get('gravedad') not in ('mayor', 'menor')
                    or any(item['id'] == oid for item in issues)):
                errors.append('Objeción incompleta o repetida en ' + role)
                continue
            reply = decisions.get(oid, {})
            resolved = (reply.get('accion') in ('corregida', 'desestimada')
                        and reply.get('justificacion') and reply.get('prueba')
                        and reply.get('manuscrito_sha256') == fingerprint)
            issues.append({**issue, 'rol': role, 'respuesta': reply, 'resuelta': bool(resolved)})
            if not resolved:
                if issue['gravedad'] == 'mayor':
                    majors += 1
                else:
                    pending.append('Objeción menor sin resolver: ' + oid)
    if set(decisions) - {item['id'] for item in issues}:
        errors.append('Hay respuestas sin objeción identificada.')
    sequential = len(evaluators) < 2 or 'secuencial' in modes
    if sequential and len(evaluators):
        pending.append('Las lecturas secuenciales no acreditan revisión independiente.')
    decision = 'revision_mayor' if errors or majors else (
        'revision_menor' if pending else 'lectura_humana')
    return {'manuscrito_sha256': fingerprint, 'decision': decision,
            'bloqueos': errors, 'pendientes': pending, 'advertencias': notes,
            'objeciones': issues, 'cambios': changes, 'modalidades': sorted(modes),
            'evaluadores_declarados': sorted(evaluators),
            'limite': 'El control de consistencia no acredita veracidad, independencia ni aceptación.'}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('revision', type=Path)
    parser.add_argument('manuscrito', type=Path)
    parser.add_argument('salida', type=Path)
    for option in ('metodo', 'estilo', 'antes', 'decisiones'):
        parser.add_argument('--' + option, type=Path)
    parser.add_argument('--estricto', action='store_true')
    args = parser.parse_args()

    def read(path):
        return json.loads(path.read_text('utf-8-sig')) if path else None

    try:
        check = assess(read(args.revision), read(args.manuscrito),
                       {'metodo': read(args.metodo), 'estilo': read(args.estilo)},
                       read(args.antes), read(args.decisiones))
        with args.salida.open('x', encoding='utf-8') as out:
            json.dump(check, out, ensure_ascii=False, indent=2)
        print(check['decision'], check['manuscrito_sha256'])
        if args.estricto and check['decision'] != 'lectura_humana':
            raise SystemExit(1)
    except (KeyError, ValueError, TypeError, AttributeError, OSError) as exc:
        parser.error(str(exc))
