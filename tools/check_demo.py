"""Check a generated demo without sending any data off the machine."""
import csv
from hashlib import sha256
import json
from pathlib import Path
import sys
import zipfile

from docx import Document
from openpyxl import load_workbook
from pptx import Presentation
from pypdf import PdfReader


def check(path):
    data = json.loads((path / 'revision.json').read_bytes())
    assert data['simulado'] is True
    assert len({row['estudio'] for row in data['resultados']}) == 3
    assert len(data['fuentes']) == 4
    assert '3 estudios' in ' '.join(p.text for p in Document(path / 'informe.docx').paragraphs)
    text = ' '.join(p.extract_text() for p in PdfReader(path / 'informe.pdf').pages)
    assert all(key in text for key in ('P1', 'P2', 'P3', 'P4', 'R1', 'R2', 'R3', 'R4'))
    assert len(Presentation(path / 'sintesis.pptx').slides) == 5
    assert load_workbook(path / 'evidencia.xlsx')['Evidencia'].max_row == 5
    assert (path / 'referencias.bib').read_text('utf8').count('@misc') == 4
    assert all((path / f'mapa-01-01.{ext}').stat().st_size for ext in ('png', 'svg'))
    html = (path / 'explorador.html').read_text('utf8')
    assert 'application/json' in html and 'DATOS SIMULADOS' in html
    with (path / 'cobertura.csv').open(encoding='utf-8-sig') as handle:
        assert sorted(int(r[2]) for r in list(csv.reader(handle))[1:]) == [0, 1, 1, 1]
    with zipfile.ZipFile(path / 'reproducibilidad.zip') as archive:
        assert archive.testzip() is None
        for line in archive.read('SHA256.txt').decode().splitlines():
            digest, name = line.split('  ', 1)
            assert sha256(archive.read(name)).hexdigest() == digest
    print('Verified the fictional demonstration and reproduction archive.')


if __name__ == '__main__':
    check(Path(sys.argv[1]))
