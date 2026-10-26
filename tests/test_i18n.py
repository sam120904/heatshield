import json
from pathlib import Path


def test_frontend_translation_key_parity():
    root = Path(__file__).resolve().parents[1] / 'frontend' / 'i18n'
    english = json.loads((root / 'en.json').read_text(encoding='utf-8'))
    hindi = json.loads((root / 'hi.json').read_text(encoding='utf-8'))
    assert english.keys() == hindi.keys()
    assert len(english) >= 40
