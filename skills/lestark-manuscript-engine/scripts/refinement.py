"""Offline refinement controller: compare drafts without relaxing evidence controls.

Only consumes explicitly supplied drafts, review records and responses. Never
calls models, fabricates review records or represents a score as peer review.
"""
import argparse
from copy import deepcopy
import importlib.util
import json
import os
from pathlib import Path
import tempfile


DOMAINS = ('problema', 'metodo', 'resumen', 'sintesis', 'evidencia', 'consecuencia')
ROLES = ('metodo', 'estilo')
MAX_ITERATIONS = 10
FROZEN_FIELDS = ('revision_sha256', 'simulado', 'tipo_revision', 'tesis', 'cribado',
                 'ids_referencias', 'citas', 'plan_sha256', 'exclusiones_plan')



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


def _load_editor():
    return _runtime_paths().load(__file__, 'lestark-journal-editor', 'dictamen.py',
                                 'einstein_dictamen')


editor = _load_editor()


def _nonempty(value):
    return isinstance(value, str) and bool(value.strip())


def _require(condition, message):
    if not condition:
        raise ValueError(message)


def _validate_bundle(manuscript, bundle):
    _require(isinstance(bundle, dict), 'Se necesita un expediente de revisión.')
    fingerprint = editor.digest(manuscript)
    reviewers = set()
    for role in ROLES:
        review = bundle.get(role)
        _require(isinstance(review, dict), 'Falta el dictamen de ' + role)
        _require(review.get('rol') == role and
                 review.get('manuscrito_sha256') == fingerprint and
                 _nonempty(review.get('evaluador')) and
                 _nonempty(review.get('conclusion')) and
                 review.get('modo') in ('subagente', 'humano') and
                 isinstance(review.get('objeciones'), list),
                 'Dictamen inválido, no independiente o desactualizado: ' + role)
        reviewers.add(review['evaluador'].strip().casefold())
        scores = review.get('puntuaciones')
        locations = review.get('ubicaciones')
        _require(isinstance(scores, dict) and set(scores) == set(DOMAINS) and
                 all(type(v) is int and v in (0, 1, 2) for v in scores.values()),
                 'Rúbrica incompleta o inválida: ' + role)
        _require(isinstance(locations, dict) and set(locations) == set(DOMAINS) and
                 all(_nonempty(v) for v in locations.values()),
                 'Falta localización en la rúbrica: ' + role)
    _require(len(reviewers) == 2, 'Se necesitan dos evaluadores declarados distintos.')
    responses = bundle.get('decisiones', [])
    _validate_responses(responses, fingerprint)
    return responses


def _validate_responses(responses, fingerprint):
    _require(isinstance(responses, list), 'Las decisiones deben ser una lista.')
    ids = set()
    for response in responses:
        _require(isinstance(response, dict) and
                 all(_nonempty(response.get(k)) for k in ('id', 'justificacion', 'prueba')) and
                 response.get('accion') in ('corregida', 'desestimada') and
                 response.get('manuscrito_sha256') == fingerprint,
                 'Resolución incompleta o de otra versión.')
        _require(response['id'] not in ids, 'Resolución duplicada: ' + response['id'])
        ids.add(response['id'])


def _stable_audit(audit):
    # Legacy citation checks traverse sets; store diagnostics in canonical
    # order so a rejected proposal also replays in a new Python process.
    for key in ('bloqueos', 'pendientes', 'advertencias'):
        audit[key] = sorted(audit[key])
    return audit


def validate_baseline(revision, manuscript, review_bundle):
    """Check a working draft. Unresolved editorial objections may remain."""
    responses = _validate_bundle(manuscript, review_bundle)
    try:
        audit = _stable_audit(editor.assess(revision, manuscript, review_bundle, responses=responses))
    except (KeyError, TypeError, AttributeError, ValueError) as exc:
        raise ValueError('Expediente de manuscrito inválido: ' + str(exc)) from exc
    _require(not audit['bloqueos'], 'Borrador no apto para refinamiento: ' +
             '; '.join(audit['bloqueos']))
    return audit


def _integrity(baseline, candidate):
    """Prevent numeric migration between blocks and silent evidence substitutions."""
    errors = []
    old, new = baseline['editorial'], candidate['editorial']
    for key in FROZEN_FIELDS:
        if old.get(key) != new.get(key):
            errors.append('Cambió metadato científico congelado: ' + key)
    for key in ('autores', 'afiliaciones', 'contribuciones', 'referencias'):
        if baseline.get(key) != candidate.get(key):
            errors.append('Cambió dato documental: ' + key)
    old_body, new_body = baseline['cuerpo'], candidate['cuerpo']
    if len(old_body) != len(new_body):
        errors.append('Cambió el número de bloques; replanificar antes de refinar.')
    else:
        for i, (a, b) in enumerate(zip(old_body, new_body)):
            if not isinstance(a, dict) or not isinstance(b, dict):
                if a != b:
                    errors.append(f'Bloque no estructurado modificado: {i}')
                continue
            if a.get('tipo') != b.get('tipo'):
                errors.append(f'Cambió el tipo de bloque: {i}')
                continue
            # Non-prose objects (tables, figures, links, etc.) are immutable.
            if a.get('tipo') not in ('texto', 'resumen', 'h1', 'h2', 'h3', 'titulo', 'claves', 'etiqueta'):
                if a != b:
                    errors.append(f'Elemento estructurado modificado: {i}')
            elif (editor.signature(str(a.get('texto', ''))) !=
                  editor.signature(str(b.get('texto', '')))):
                errors.append(f'Cambió la firma cuantitativa del bloque: {i}')
            if {k: v for k, v in a.items() if k != 'texto'} != {k: v for k, v in b.items() if k != 'texto'}:
                errors.append(f'Cambió metadato de bloque: {i}')
    def trail(meta):
        return [(c.get('bloque'), c.get('ids'), c.get('publicaciones'), c.get('comparador'),
                 c.get('tipo'), c.get('section_id'), c.get('objecion')) for c in meta['afirmaciones']]
    if trail(old) != trail(new):
        errors.append('Cambió el vínculo de afirmación/evidencia o comparador.')
    return errors


def evaluate_candidate(revision, baseline, candidate, baseline_reviews, candidate_reviews):
    """Pure gate used by the main engine; never trusts a supplied acceptance flag."""
    baseline_audit = validate_baseline(revision, baseline, baseline_reviews)
    errors = []
    comparison = {}
    audit = None
    try:
        responses = _validate_bundle(candidate, candidate_reviews)
        fingerprint = editor.digest(candidate)
        prior_responses = candidate_reviews.get('decisiones_anteriores', [])
        _validate_responses(prior_responses, fingerprint)
        audit = _stable_audit(editor.assess(revision, candidate, candidate_reviews, previous=baseline,
                                             responses=responses))
        errors.extend(audit['bloqueos'])
        errors.extend(_integrity(baseline, candidate))
        # All substantive or editorial pending work must be closed. A fictional
        # demonstration can pass the algorithm but remains explicitly simulated.
        pending = [p for p in audit['pendientes']
                   if not (revision.get('simulado') and p == 'Simulación. No usar como evidencia real.')]
        errors.extend(pending)
        errors.extend('Objeción actual no resuelta: ' + i['id']
                      for i in audit['objeciones'] if not i['resuelta'])
        former = {i['id'] for i in baseline_audit['objeciones'] if not i['resuelta']}
        previous_ids = {r['id'] for r in prior_responses}
        current_ids = {r['id'] for r in responses}
        errors.extend('Resolución repetida en ambos expedientes: ' + i
                      for i in sorted(previous_ids & current_ids))
        errors.extend('Falta resolución explícita de objeción anterior: ' + i
                      for i in sorted(former - previous_ids - current_ids))
        errors.extend('Respuesta anterior sin objeción pendiente: ' + i
                      for i in sorted(previous_ids - former))
        improvement = False
        for role in ROLES:
            old, new = baseline_reviews[role], candidate_reviews[role]
            if (old['evaluador'].strip().casefold() != new['evaluador'].strip().casefold()
                    or old['modo'] != new['modo']):
                errors.append('Evaluador no comparable: ' + role)
            deltas = {d: new['puntuaciones'][d] - old['puntuaciones'][d] for d in DOMAINS}
            comparison[role] = {'antes': old['puntuaciones'], 'despues': new['puntuaciones'],
                                'deltas': deltas}
            errors.extend(f'Regresión {role}/{d}: {change}' for d, change in deltas.items() if change < 0)
            improvement |= any(deltas[d] > 0 for d in ('sintesis', 'resumen'))
        if not improvement:
            errors.append('Sin mejora explícita de síntesis o resumen.')
        if editor.digest(baseline) == fingerprint:
            errors.append('El candidato no modifica el manuscrito.')
    except (KeyError, TypeError, AttributeError, ValueError) as exc:
        errors.append('Candidato o expediente inválido: ' + str(exc))
    accepted = not errors
    return {'accepted': accepted, 'decision': 'accepted' if accepted else 'rejected',
            'simulado': bool(revision.get('simulado')), 'bloqueos': sorted(errors),
            'evaluacion': audit, 'comparacion': comparison,
            'baseline_sha256': editor.digest(baseline), 'candidate_sha256': editor.digest(candidate),
            'limite': 'Decisión interna sobre consistencia y rúbrica declarada, no veracidad ni aceptación editorial.'}


def _json(path):
    _require(not path.is_symlink() and path.is_file(), 'Archivo de historial ausente o inseguro: ' + str(path))
    return json.loads(path.read_text(encoding='utf-8-sig'))


def _atomic_create(path, data):
    """Atomically add a log entry, without replacing an existing iteration."""
    _require(not path.exists() and not path.is_symlink(), 'La entrada ya existe: ' + str(path))
    fd, scratch = tempfile.mkstemp(dir=path.parent, prefix='.refine-', suffix='.tmp')
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as out:
            json.dump(data, out, ensure_ascii=False, indent=2, allow_nan=False)
            out.write('\n')
            out.flush()
            os.fsync(out.fileno())
        # Atomic create-if-absent on local filesystems. Concurrent proposals do
        # not overwrite one another; losing caller must reload and retry.
        os.link(scratch, path)
    finally:
        Path(scratch).unlink(missing_ok=True)


def _record(payload):
    return {'payload': payload, 'sha256': editor.digest(payload)}


def _verify(record):
    _require(isinstance(record, dict) and record.get('sha256') == editor.digest(record.get('payload')),
             'Huella del historial inválida.')
    return record['payload']


def initialize(project_dir, revision, manuscript, review_bundle, max_iterations=3):
    """Create a dedicated refinement directory (must not already exist)."""
    _require(type(max_iterations) is int and 1 <= max_iterations <= MAX_ITERATIONS,
             'Límite de iteraciones inválido.')
    audit = validate_baseline(revision, manuscript, review_bundle)
    folder = Path(project_dir)
    _require(not folder.is_symlink(), 'Directorio inseguro.')
    folder.mkdir(parents=False, exist_ok=False)
    payload = {'version': 1, 'iteration': 0, 'max_iterations': max_iterations,
               'revision': revision, 'revision_sha256': editor.digest(revision),
               'manuscript': manuscript, 'manuscript_sha256': editor.digest(manuscript),
               'review_bundle': review_bundle, 'audit': audit}
    _atomic_create(folder / '0000.json', _record(payload))
    return status(folder)


def _replay(records):
    """Verify each linked snapshot and independently recompute every decision."""
    _require(isinstance(records, list) and 1 <= len(records) <= MAX_ITERATIONS + 1,
             'No existe historial válido.')
    accepted = None
    for index, record in enumerate(records):
        payload = _verify(record)
        _require(payload['iteration'] == index, 'Iteración de historial incorrecta.')
        if index == 0:
            _require(payload.get('version') == 1 and
                     type(payload.get('max_iterations')) is int and
                     1 <= payload['max_iterations'] <= MAX_ITERATIONS and
                     len(records) - 1 <= payload['max_iterations'] and
                     payload['revision_sha256'] == editor.digest(payload['revision']) and
                     payload['manuscript_sha256'] == editor.digest(payload['manuscript']),
                     'Instantánea inicial modificada o límite inválido.')
            audit = validate_baseline(payload['revision'], payload['manuscript'],
                                      payload['review_bundle'])
            _require(audit == payload['audit'], 'Dictamen inicial inconsistente.')
            accepted = payload
        else:
            _require(payload['previous_record_sha256'] == records[index - 1]['sha256'] and
                     payload['revision_sha256'] == records[0]['payload']['revision_sha256'] and
                     payload['baseline_sha256'] == accepted['manuscript_sha256'] and
                     payload['manuscript_sha256'] == editor.digest(payload['manuscript']),
                     'Historial o instantánea alterada.')
            expected = evaluate_candidate(records[0]['payload']['revision'], accepted['manuscript'],
                                          payload['manuscript'], accepted['review_bundle'],
                                          payload['review_bundle'])
            _require(expected == payload['result'], 'Decisión de refinamiento inconsistente.')
            if expected['accepted']:
                accepted = payload
    return accepted


def _history(project_dir):
    folder = Path(project_dir)
    _require(folder.is_dir() and not folder.is_symlink(), 'Directorio de refinamiento ausente o inseguro.')
    records = []
    for index, path in enumerate(sorted(folder.glob('[0-9][0-9][0-9][0-9].json'))):
        _require(path.name == f'{index:04d}.json' and index <= MAX_ITERATIONS,
                 'Secuencia de historial incompleta o excedida.')
        records.append(_json(path))
    return records, _replay(records)


def verify_history(records, revision, baseline, baseline_reviews):
    """Bind portable history to the main engine's independently frozen inputs."""
    accepted = _replay(records)
    first = records[0]['payload']
    _require(first['revision'] == revision and first['manuscript'] == baseline and
             first['review_bundle'] == baseline_reviews,
             'Historial no corresponde a la evidencia congelada y borrador inicial.')
    return {'manuscript': deepcopy(accepted['manuscript']),
            'review_bundle': deepcopy(accepted['review_bundle']),
            'accepted_iteration': accepted['iteration'],
            'accepted_sha256': accepted['manuscript_sha256'],
            'history_sha256': records[-1]['sha256']}


def history_bundle(project_dir):
    """Export a portable refinement stage artifact, including every proposal."""
    records, accepted = _history(project_dir)
    return {'manuscript': deepcopy(accepted['manuscript']),
            'review_bundle': deepcopy(accepted['review_bundle']),
            'history': records}


def status(project_dir):
    records, accepted = _history(project_dir)
    first = records[0]['payload']
    count = len(records) - 1
    return {'iterations': count, 'max_iterations': first['max_iterations'],
            'remaining': first['max_iterations'] - count,
            'revision_sha256': first['revision_sha256'],
            'accepted_iteration': accepted['iteration'],
            'accepted_sha256': accepted['manuscript_sha256'],
            'manuscript': deepcopy(accepted['manuscript']),
            'review_bundle': deepcopy(accepted['review_bundle']),
            'simulado': bool(first['revision'].get('simulado')),
            'history_sha256': records[-1]['sha256']}


def propose(project_dir, candidate, review_bundle):
    records, accepted = _history(project_dir)
    first = records[0]['payload']
    index = len(records)
    _require(index <= first['max_iterations'], 'Se agotaron las iteraciones; no hay cambio de versión.')
    result = evaluate_candidate(first['revision'], accepted['manuscript'], candidate,
                                accepted['review_bundle'], review_bundle)
    payload = {'iteration': index, 'previous_record_sha256': records[-1]['sha256'],
               'revision_sha256': first['revision_sha256'],
               'baseline_sha256': accepted['manuscript_sha256'],
               'manuscript': candidate, 'manuscript_sha256': editor.digest(candidate),
               'review_bundle': review_bundle, 'result': result}
    _atomic_create(Path(project_dir) / f'{index:04d}.json', _record(payload))
    return {**result, 'state': status(project_dir)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    init = sub.add_parser('init')
    init.add_argument('project', type=Path)
    init.add_argument('revision', type=Path)
    init.add_argument('manuscript', type=Path)
    init.add_argument('review_bundle', type=Path)
    init.add_argument('--max-iterations', type=int, default=3)
    proposal = sub.add_parser('propose')
    proposal.add_argument('project', type=Path)
    proposal.add_argument('manuscript', type=Path)
    proposal.add_argument('review_bundle', type=Path)
    inspect = sub.add_parser('status')
    inspect.add_argument('project', type=Path)
    export = sub.add_parser('bundle')
    export.add_argument('project', type=Path)
    args = parser.parse_args()
    try:
        if args.command == 'init':
            result = initialize(args.project, _json(args.revision), _json(args.manuscript),
                                _json(args.review_bundle), args.max_iterations)
        elif args.command == 'propose':
            result = propose(args.project, _json(args.manuscript), _json(args.review_bundle))
        elif args.command == 'bundle':
            result = history_bundle(args.project)
        else:
            result = status(args.project)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        if args.command == 'propose' and not result['accepted']:
            raise SystemExit(1)
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        parser.error(str(exc))


if __name__ == '__main__':
    main()
