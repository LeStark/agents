"""Materialize an approved visual plan from a frozen evidence revision.

Output is a private handoff: editable table blocks, figure bundles and assets.
It does not write prose or bypass manuscript/editorial validation.
"""
import argparse
import importlib.util
import json
from pathlib import Path
import shutil
import tempfile


def module(name):
    p = Path(__file__).absolute().with_name(name + '.py')
    if p.is_symlink() or not p.is_file():
        raise ValueError('Missing packaged module: '+name)
    s = importlib.util.spec_from_file_location('_einstein_visual_'+name, p)
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


def materialize(revision, plan, destination):
    vp, tables, figures = module('visual_plan'), module('scientific_tables'), module('scientific_figures')
    plan = vp.validate_visual_plan(revision, plan)
    output = Path(destination).absolute()
    if output.exists() or output.is_symlink() or not output.parent.is_dir():
        raise ValueError('Choose a new output folder in an existing directory.')
    approved = [x for x in plan['entries'] if x['state'] == 'aprobada']
    if not approved:
        raise ValueError('No visual entries were explicitly approved.')
    rows = {x['id']: x for x in revision['resultados']}
    result = {'revision_sha256': vp.digest(revision), 'plan_sha256': vp.digest(plan),
              'items': [], 'limitations': ['Validate source evidence and inspect the rendered manuscript.',
              'PRISMA requires a reconciled screening record; verify source decisions.']}
    with tempfile.TemporaryDirectory(prefix='.visual-work-', dir=output.parent) as tmp:
        stage = Path(tmp)/'output'
        stage.mkdir()
        (stage/'assets').mkdir()
        (stage/'figures').mkdir()
        (stage/'generator').mkdir()
        generator = Path(__file__).absolute().with_name('scientific_figures.py').read_bytes()
        (stage/'generator'/'scientific_figures.py').write_bytes(generator)
        from hashlib import sha256
        result['generator_sha256'] = sha256(generator).hexdigest()
        for n, entry in enumerate(approved, 1):
            spec = dict(entry['spec'])
            if entry['role'] == 'tabla':
                element = tables.attach_table(revision, spec)
                result['items'].append({'id':entry['id'],'section_id':entry['section_id'],
                                        'tipo':'tabla','elemento':element})
            else:
                source = ('Registro de cribado' if spec['kind'] == 'prisma' else
                          '; '.join(sorted({rows[r]['publicacion'] for r in spec['ids']})))
                ref = spec.get('referencia') or 'Figura '+str(n)
                spec['referencia'] = ref
                spec['leyenda'] = spec.get('leyenda') or f"{ref}. {spec['title']}. Fuente: {source}"
                folder = stage/'figures'/entry['id']
                manifest = figures.create(revision, spec, folder)
                element = manifest.get('elemento_figura')
                if element:
                    target = stage/'assets'/element['archivo']
                    if target.exists(): raise ValueError('Duplicate figure filename.')
                    shutil.copyfile(folder/element['archivo'], target)
                result['items'].append({'id':entry['id'],'section_id':entry['section_id'],
                    'tipo':'figura','elemento':element,'spec':spec,
                    'manifest':f"figures/{entry['id']}/manifest.json",
                    'estado':'lista_para_redaccion' if element else 'suplementaria_pendiente_integracion'})
        (stage/'visual_plan.json').write_text(json.dumps(plan,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        (stage/'handoff.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        output.mkdir()
        try:
            shutil.copytree(stage,output,dirs_exist_ok=True)
        except BaseException:
            shutil.rmtree(output)
            raise
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('revision',type=Path)
    p.add_argument('plan',type=Path)
    p.add_argument('output',type=Path)
    a=p.parse_args()
    try:
        result=materialize(json.loads(a.revision.read_text('utf-8-sig')),
            json.loads(a.plan.read_text('utf-8-sig')),a.output)
        print(json.dumps(result,ensure_ascii=False,indent=2))
    except (KeyError,ValueError,TypeError,OSError,ImportError) as ex: p.error(str(ex))

if __name__ == '__main__': main()
