"""Local citation, editorial and blinded-comparison gates; no model calls."""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import secrets
import unicodedata


DOMAINS = ('problema', 'metodo', 'resumen', 'sintesis', 'evidencia', 'consecuencia')
MODES = ('subagente', 'secuencial', 'humano')
LIMITS = [
    'Las métricas bibliográficas comparan IDs con un conjunto aprobado y congelado; '
    'no miden exhaustividad de búsqueda, pertinencia semántica ni veracidad.',
    'La rúbrica es local, no validada, y no equivale a SANRA ni a evaluación por pares.',
    'Identidad, modalidad, independencia y ceguera de los evaluadores son declaradas; '
    'el programa no las certifica. La entrega no significa aceptación editorial.',
]


def digest(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True, ensure_ascii=False,
                                     allow_nan=False).encode()).hexdigest()


def _require(condition, message):
    if not condition:
        raise ValueError(message)


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def _evaluator_id(value):
    _require(_text(value), 'Identidad de evaluador vacía.')
    return ' '.join(unicodedata.normalize('NFKC', value).casefold().split())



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


def _dictamen():
    return _runtime_paths().load(__file__, 'lestark-journal-editor', 'dictamen.py',
                                 '_einstein_dictamen')


def _ids(value, field):
    _require(isinstance(value, list) and all(_text(x) for x in value), f'{field}: IDs inválidos.')
    _require(len(value) == len(set(value)), f'{field}: IDs duplicados.')
    return set(value)


def citation_metrics(revision, article, approved_reference_set):
    """Measure ID overlap with a pre-declared reference set, not evidence truth."""
    _require(approved_reference_set['revision_sha256'] == digest(revision),
             'El conjunto bibliográfico pertenece a otra matriz.')
    approved = _ids(approved_reference_set['ids'], 'Conjunto aprobado')
    mandatory = _ids(approved_reference_set.get('required_ids', []), 'Conjunto obligatorio')
    _require(bool(approved), 'El conjunto aprobado no puede estar vacío.')
    _require(approved <= set(revision['fuentes']), 'Conjunto aprobado contiene publicaciones ajenas.')
    _require(mandatory <= approved, 'Las referencias obligatorias deben estar aprobadas.')
    actual = _ids(article['editorial']['ids_referencias'], 'Manuscrito')
    tp = len(actual & approved)
    precision = tp / len(actual) if actual else 0.0
    recall = tp / len(approved)
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {'precision': precision, 'recall': recall, 'f1': f1,
            'approved_count': len(approved), 'cited_count': len(actual), 'overlap_count': tp,
            'outside_approved': sorted(actual - approved), 'missing_approved': sorted(approved - actual),
            'missing_required': sorted(mandatory - actual),
            'approved_set_sha256': digest(approved_reference_set),
            'scope': 'Solapamiento de IDs con el conjunto declarado; no cobertura de toda la literatura.'}


def _rubric(record):
    scores = record['puntuaciones']
    locations = record['ubicaciones']
    _require(isinstance(scores, dict) and set(scores) == set(DOMAINS),
             'La rúbrica debe puntuar los seis dominios.')
    _require(isinstance(locations, dict) and set(locations) == set(DOMAINS),
             'La rúbrica requiere localizadores para los seis dominios.')
    _require(all(type(scores[k]) is int and 0 <= scores[k] <= 2 for k in DOMAINS),
             'Puntuaciones válidas: enteros 0, 1, 2.')
    _require(all(_text(locations[k]) for k in DOMAINS), 'Falta ubicación específica de una puntuación.')
    return scores


def compare_rubrics(baseline_scores, candidate_scores):
    for s in (baseline_scores, candidate_scores):
        _require(isinstance(s, dict) and set(s) == set(DOMAINS)
                 and all(type(v) is int and 0 <= v <= 2 for v in s.values()),
                 'Puntuaciones comparativas inválidas.')
    deltas = {d: candidate_scores[d] - baseline_scores[d] for d in DOMAINS}
    regressions = [d for d in DOMAINS if deltas[d] < 0]
    improved = [d for d in ('resumen', 'sintesis') if deltas[d] > 0]
    return {'deltas': deltas, 'regressions': regressions, 'improvements': improved,
            'recommended': not regressions and bool(improved)}


def _visible(article):
    # Do not expose ledger, process metadata, revision number or private mapping.
    return {k: article[k] for k in ('titulo', 'resumen', 'cuerpo', 'referencias',
                                     'highlights', 'claves', 'autores', 'afiliaciones',
                                     'contribuciones') if k in article}


def _packet(revision, baseline, candidate, key):
    sources = {'baseline': baseline, 'candidate': candidate}
    order = key['labels']
    _require(isinstance(order, dict) and set(order) == {'A', 'B'}
             and set(order.values()) == {'baseline', 'candidate'}, 'Orden de ciego inválido.')
    abstracts, manuscripts = {}, {}
    for label in ('A', 'B'):
        article = sources[order[label]]
        abstracts[label] = article.get('resumen', '')
        manuscripts[label] = _visible(article)
    return {'pair_id': key['pair_id'], 'evaluador': key['evaluador'],
            'phase_one': {'abstracts': abstracts,
                          'instruction': 'Leer ambos resúmenes sin título. Registrar problema, resultado, comparador, límite y consecuencia.'},
            'phase_two': {'manuscripts': manuscripts, 'evidence': {k: revision[k] for k in
                         ('pregunta', 'alcance', 'tesis', 'fuentes', 'resultados', 'cribado', 'pendientes',
                          'busqueda', 'relaciones', 'simulado') if k in revision},
                          'instruction': 'Leer íntegramente con igual acceso a evidencia. Puntuar seis dominios de 0 a 2 y señalar defectos críticos y localizadores.'},
            'rubric': list(DOMAINS), 'rating_instruction': 'Registrar si reconoció alguna versión. No compartir el dictamen antes de terminar.'}


def prepare_blind_pair(revision, baseline, candidate, evaluator, *, seed=None):
    """Return evaluator packet and private key separately; order random unless a seed is supplied."""
    _require(_text(evaluator), 'Identifique al evaluador real u operativo.')
    rh, bh, ch = digest(revision), digest(baseline), digest(candidate)
    _require(bh != ch, 'Comparación requiere dos manuscritos distintos.')
    for item in (baseline, candidate):
        _require(item['editorial']['revision_sha256'] == rh, 'Las versiones deben usar la misma matriz.')
    token = secrets.token_hex(32) if seed is None else str(seed)
    nonce = digest({'token': token, 'evaluador': evaluator, 'baseline': bh, 'candidate': ch})
    flip = bool(int(nonce[-1], 16) % 2)
    key = {'pair_id': nonce, 'evaluador': evaluator, 'revision_sha256': rh,
           'baseline_sha256': bh, 'candidate_sha256': ch,
           'labels': {'A': 'baseline' if flip else 'candidate', 'B': 'candidate' if flip else 'baseline'}}
    packet = _packet(revision, baseline, candidate, key)
    key['packet_sha256'] = digest(packet)
    return packet, key


def compare_blind_pairs(revision, baseline, candidate, comparison):
    """Verify matching frozen blind packets and compare every review independently."""
    for item in (baseline, candidate):
        _require(item['editorial']['revision_sha256'] == digest(revision), 'Par de otra matriz.')
    pairs = comparison['pairs']
    _require(isinstance(pairs, list) and len(pairs) >= 2, 'Se requieren al menos dos pares evaluados.')
    evaluators, pair_ids, results, blockers = set(), set(), [], []
    for pair in pairs:
        key, ratings = pair['key'], pair['ratings']
        _require(key['revision_sha256'] == digest(revision)
                 and key['baseline_sha256'] == digest(baseline)
                 and key['candidate_sha256'] == digest(candidate), 'Par ciego de versiones distintas.')
        evaluator = key['evaluador']
        identity = _evaluator_id(evaluator)
        _require(identity not in evaluators, 'Evaluador ciego duplicado o ausente.')
        _require(_text(key['pair_id']) and key['pair_id'] not in pair_ids, 'ID de par duplicado o ausente.')
        evaluators.add(identity)
        pair_ids.add(key['pair_id'])
        packet = _packet(revision, baseline, candidate, key)
        _require(digest(packet) == key['packet_sha256'] == ratings['packet_sha256'], 'Paquete ciego cambiado.')
        _require(ratings['evaluador'] == evaluator and ratings['modo'] in MODES,
                 'Identidad o modalidad declarada no coincide.')
        _require(type(ratings['reconocida']) is bool, 'Declare si reconoció una versión.')
        _require(set(ratings['ratings']) == {'A', 'B'}, 'Se requieren las dos lecturas de cada par.')
        for entry in ratings['ratings'].values():
            _rubric(entry)
            defects = entry['defectos_criticos']
            _require(isinstance(defects, list) and all(_text(x) for x in defects), 'Defectos críticos inválidos.')
        baseline_label = next(k for k, v in key['labels'].items() if v == 'baseline')
        candidate_label = next(k for k, v in key['labels'].items() if v == 'candidate')
        old, new = ratings['ratings'][baseline_label], ratings['ratings'][candidate_label]
        result = compare_rubrics(old['puntuaciones'], new['puntuaciones'])
        if not result['recommended']:
            blockers.append(f'{evaluator}: regresión o ausencia de mejora en resumen/síntesis.')
        if any(value == 0 for value in new['puntuaciones'].values()):
            blockers.append(f'{evaluator}: dominio del candidato ausente o erróneo (0).')
        if new['defectos_criticos']:
            blockers.append(f'{evaluator}: candidato con defectos críticos.')
        if ratings['reconocida'] or ratings['modo'] == 'secuencial':
            blockers.append(f'{evaluator}: comparación no acreditada como ciega e independiente.')
        results.append({'evaluador': evaluator, 'modo': ratings['modo'], 'reconocida': ratings['reconocida'],
                        'baseline': old, 'candidate': new, **result})
    return {'recommended': not blockers, 'blockers': blockers, 'ratings': results,
            'scope': 'Comparación según evaluadores declarados, no verificación de su independencia.'}


def validate(revision, article, reviews, approved_reference_set, *, responses=None,
             comparison=None, baseline=None):
    """Re-run existing editorial controls; fail closed on bad data or unresolved defects."""
    blockers, report, metrics, compared = [], None, None, None
    rh, ah = digest(revision), digest(article)
    simulation = bool(revision.get('simulado') or article.get('editorial', {}).get('simulado'))
    changed = baseline is not None and digest(baseline) != ah
    try:
        identities = set()
        for role in ('metodo', 'estilo'):
            review = reviews[role]
            identity = _evaluator_id(review['evaluador'])
            _require(identity not in identities, 'Evaluador metodológico y editorial duplicado.')
            identities.add(identity)
            _require(review['modo'] in MODES and review['modo'] != 'secuencial',
                     f'Dictamen {role}: modalidad no independiente o inválida.')
            scores = _rubric(review)
            if any(value == 0 for value in scores.values()):
                blockers.append(f'Dictamen {role}: dominio ausente o erróneo (0).')
            _require(review['manuscrito_sha256'] == ah, f'Dictamen {role} no corresponde a esta versión.')
        report = _dictamen().assess(revision, article, reviews, previous=baseline if changed else None,
                                    responses=responses)
        blockers.extend(report['bloqueos'])
        # dictamen records unresolved major issues separately from its general blockers.
        blockers.extend(f'Objeción sin resolver: {x["id"]}' for x in report['objeciones'] if not x['resuelta'])
        blockers.extend(x for x in report['pendientes'] if not (simulation and x == 'Simulación. No usar como evidencia real.'))
        _require(bool(article['editorial'].get('simulado')) == bool(revision.get('simulado')),
                 'Marcador de simulación incoherente.')
    except (KeyError, ValueError, TypeError, AttributeError, OSError, RuntimeError) as ex:
        blockers.append(f'Control editorial inválido: {ex}')
    try:
        metrics = citation_metrics(revision, article, approved_reference_set)
        if metrics['outside_approved']:
            blockers.append('Citas fuera del conjunto aprobado.')
        if metrics['missing_required']:
            blockers.append('Referencias obligatorias ausentes.')
    except (KeyError, ValueError, TypeError, AttributeError) as ex:
        blockers.append(f'Conjunto bibliográfico inválido: {ex}')
    if changed or comparison is not None:
        try:
            _require(baseline is not None and changed and comparison is not None,
                     'Una versión modificada requiere comparación ciega con el borrador.')
            compared = compare_blind_pairs(revision, baseline, article, comparison)
            blockers.extend(compared['blockers'])
        except (KeyError, ValueError, TypeError, AttributeError) as ex:
            blockers.append(f'Comparación inválida: {ex}')
    return {'stage': 'validate', 'status': 'blocked' if blockers else 'pass',
            'revision_sha256': rh, 'manuscript_sha256': ah,
            'simulation_only': simulation, 'dictamen': report, 'citations': metrics, 'comparison': compared,
            'blockers': blockers, 'limitations': LIMITS + (['Simulación: no usar como evidencia científica real.'] if simulation else []),
            'inputs': {'approved_reference_set': approved_reference_set, 'comparison': comparison}}


def _read(path):
    return json.loads(Path(path).read_text('utf-8-sig'))


def _write(path, data):
    with Path(path).open('x', encoding='utf-8') as out:
        json.dump(data, out, ensure_ascii=False, indent=2, allow_nan=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    blind = commands.add_parser('blind')
    for name in ('revision', 'baseline', 'candidate', 'evaluator', 'packet', 'private_key'):
        blind.add_argument(name)
    check = commands.add_parser('validate')
    for name in ('revision', 'article', 'review_bundle', 'approved_references', 'output'):
        check.add_argument(name)
    check.add_argument('--baseline')
    check.add_argument('--comparison')
    args = parser.parse_args()
    try:
        revision = _read(args.revision)
        if args.command == 'blind':
            _require(Path(args.packet).resolve() != Path(args.private_key).resolve(), 'Use archivos separados.')
            packet, key = prepare_blind_pair(revision, _read(args.baseline), _read(args.candidate), args.evaluator)
            _require(not Path(args.packet).exists() and not Path(args.private_key).exists(), 'No sobrescriba archivos.')
            _write(args.private_key, key)
            _write(args.packet, packet)
        else:
            bundle = _read(args.review_bundle)
            result = validate(revision, _read(args.article), {'metodo': bundle['metodo'], 'estilo': bundle['estilo']},
                              _read(args.approved_references), responses=bundle.get('decisiones'),
                              comparison=_read(args.comparison) if args.comparison else None,
                              baseline=_read(args.baseline) if args.baseline else None)
            _write(args.output, result)
            if result['status'] != 'pass':
                raise SystemExit(1)
    except (KeyError, ValueError, TypeError, AttributeError, OSError, RuntimeError) as ex:
        parser.error(str(ex))


if __name__ == '__main__':
    main()
