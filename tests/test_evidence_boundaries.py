"""Behavioral regressions; these do not certify literary conclusions."""
from __future__ import annotations
import importlib.util
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

sys.dont_write_bytecode=True
ROOT=Path(__file__).resolve().parent.parent
SKILL=ROOT/'skills/writer-novel-style-distiller'
spec=importlib.util.spec_from_file_location('test_ingest',SKILL/'scripts/ingest_novel.py')
ingest=importlib.util.module_from_spec(spec);spec.loader.exec_module(ingest)

class IngestBoundaries(unittest.TestCase):
    def test_short_prefix_preserved(self):
        units,_,warnings=ingest.split_units('我想起那一天。\n第一章 开始\n有人来了。\n第二章 以后\n有人走了。')
        self.assertEqual(units[0]['text'],'我想起那一天。')
        self.assertEqual(units[0]['kind'],'preface_or_prologue')
        self.assertTrue(any('preserved' in w for w in warnings))

    def test_tici_is_candidate_not_discarded(self):
        text,_=ingest.normalize_lines('题辞\n我今日愿再看一眼。\n第一章 开始\n门开了。\n第二章 后来\n门关了。')
        units,_,_=ingest.split_units(text)
        self.assertEqual(units[0]['kind'],'paratext_candidate')
        self.assertIn('愿再看',units[0]['text'])

    def test_afterword_kept_and_separate(self):
        self.assertEqual(ingest.structural_role('作者后记'),'author_afterword')
        self.assertEqual(ingest.structural_role('楔子'),'prologue')
        self.assertEqual(ingest.structural_role('序言'),'paratext_candidate')

    def test_manifest_does_not_claim_automatic_attribution(self):
        with tempfile.TemporaryDirectory() as temp:
            r=Path(temp);source=r/'demo.txt';source.write_text('题辞\n我想起了故乡。\n第一章 开始\n第一段。\n第二章 以后\n第二段。')
            p=subprocess.run([sys.executable,'-B',str(SKILL/'scripts/ingest_novel.py'),str(source),'--output',str(r/'work')],capture_output=True,text=True)
            self.assertEqual(p.returncode,0,p.stderr)
            d=json.loads((r/'work/source-manifest.json').read_text())
            self.assertEqual(d['classification_status'],'pending_review')
            self.assertTrue(d['paratext_candidates'])
            self.assertEqual(d['literary_paratext_units'],[])

class CatalogBoundaries(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.skill = Path(temp.name) / SKILL.name
        shutil.copytree(SKILL, self.skill)
        self.profiles = self.skill / 'profiles'

    def check_failure(self, expected):
        script = self.skill / 'scripts/validate_builtin_profiles.py'
        result = subprocess.run([sys.executable, '-B', str(script)], capture_output=True, encoding='utf-8')
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn(expected, ' '.join(json.loads(result.stdout)['errors']))

    def test_unregistered_profile_rejected(self):
        (self.profiles / 'draft').mkdir()
        self.check_failure('catalog and profile directories disagree')

    def test_missing_profile_rejected(self):
        catalog = self.profiles / 'CATALOG.md'
        row = '| 099 | [Test](099-absent/README.md) | title | details |'
        catalog.write_text(catalog.read_text(encoding='utf-8') + '\n' + row + '\n', encoding='utf-8')
        self.check_failure('099-absent: catalog and profile directories disagree')

    def test_duplicate_or_incorrect_number_rejected(self):
        catalog = self.profiles / 'CATALOG.md'
        text = catalog.read_text(encoding='utf-8')
        catalog.write_text(text.replace('| 002 |', '| 001 |'), encoding='utf-8')
        self.check_failure('duplicate or mismatched profile number')

    def test_wrong_manifest_slug_rejected(self):
        path = self.profiles / '002-longzu-jiangnan/source-manifest.json'
        manifest = json.loads(path.read_text(encoding='utf-8'))
        manifest['profile_slug'] = '099-unlisted'
        path.write_text(json.dumps(manifest), encoding='utf-8')
        self.check_failure('profile_slug must match the directory')

    def test_source_book_rejected(self):
        path = self.profiles / '001-gushixinbian-luxun/source.epub'
        path.write_bytes(b'private test source')
        self.check_failure('unexpected file type')


class PackagingBoundaries(unittest.TestCase):
    def test_raw_and_benchmark_filtered_even_when_skipping_validation(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)/'demo';root.mkdir();(root/'SKILL.md').write_text('synthetic package test')
            (root/'raw.txt').write_text('private fixture')
            for name in ('raw.TXT','original.EPUB','source.docx','pages.xhtml','chapters.jsonl','private.zip'):
                (root/name).write_text('private fixture')
            (root/'reports').mkdir()
            (root/'reports/private.md').write_text('private comparison')
            (root/'luxun-source-manifest.json').write_text('{}')
            (root/'LUXUN_AUDIT_BENCHMARK.md').write_text('repository only')
            (root/'benmark').mkdir();(root/'benmark/report.md').write_text('repository only')
            (root/'dist').mkdir();(root/'dist/nested.zip').write_bytes(b'old archive')
            out=Path(temp)/'output'
            p=subprocess.run([sys.executable,'-B',str(SKILL/'scripts/package_skill.py'),str(root),'--output',str(out),'--skip-validation'],capture_output=True,text=True)
            self.assertEqual(p.returncode,0,p.stdout+p.stderr)
            with zipfile.ZipFile(out/'demo.zip') as z:
                self.assertEqual(z.namelist(),['demo/SKILL.md'])

if __name__=='__main__':unittest.main()
