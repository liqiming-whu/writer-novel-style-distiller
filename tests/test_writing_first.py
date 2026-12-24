"""Structural regressions only: these tests do not grade prose or source fidelity."""
from pathlib import Path
import importlib.util
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest

REPO = Path(__file__).resolve().parents[1]
SKILL = REPO / 'skills/writer-novel-style-distiller'
SCRIPTS = SKILL / 'scripts'
spec = importlib.util.spec_from_file_location('writing_first_sections', SCRIPTS / 'profile_sections.py')
sections = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sections)


class WritingFirstTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='writing-first-')
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)

    def initialize(self, audit=False, title='写作示例', status='unknown'):
        command = [sys.executable, '-B', str(SCRIPTS / 'init_profile.py'),
                   '--output', str(self.base), '--skill-name', 'writer-sample-style-fixture',
                   '--profile-name', title, '--protagonist', '示例人物']
        command.extend(['--completion-status', status])
        if audit:
            command.append('--with-audit')
        result = subprocess.run(command, capture_output=True, text=True,
                                env={**os.environ, 'PYTHONDONTWRITEBYTECODE': '1'})
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return self.base / 'writer-sample-style-fixture'

    def fill(self, root):
        for path in root.rglob('*.md'):
            text = path.read_text(encoding='utf-8')
            text = text.replace('{{OPTIONAL_HUMOR_AUDIT_SECTION}}', '')
            text = re.sub(r'\{\{[A-Z0-9_]*_SCORE\}\}', '8.0', text)
            text = re.sub(r'\{\{[^{}]+\}\}', '测试内容', text)
            path.write_text(text, encoding='utf-8')
        path = root / 'references/source-manifest.json'
        manifest = json.loads(path.read_text(encoding='utf-8'))
        manifest['source_files'] = [{'source_id': 'T01', 'file_name': 'fixture.txt', 'sha256': '0' * 64}]
        manifest['corpus']['effective_characters'] = 10000
        path.write_text(json.dumps(manifest, ensure_ascii=False), encoding='utf-8')
        return root

    def validate(self, root):
        result = subprocess.run([sys.executable, '-B', str(SCRIPTS / 'validate_profile.py'), str(root)],
                                capture_output=True, text=True)
        self.assertNotIn('Traceback', result.stderr)
        return result.returncode, json.loads(result.stdout)

    def append(self, root, name, text):
        path = root / 'references' / name
        path.write_text(path.read_text(encoding='utf-8') + '\n' + text, encoding='utf-8')

    def test_default_initialization_has_no_scores(self):
        root = self.fill(self.initialize())
        self.assertFalse((root / 'references/audit-report.md').exists())
        manifest = json.loads((root / 'references/source-manifest.json').read_text())
        self.assertFalse(manifest['presentation']['audit_requested'])
        self.assertIsNone(manifest['presentation']['audit_document'])
        code, payload = self.validate(root)
        self.assertEqual(code, 0, payload)

    def test_with_audit_initialization_and_validation(self):
        root = self.fill(self.initialize(audit=True))
        manifest = json.loads((root / 'references/source-manifest.json').read_text())
        self.assertTrue(manifest['presentation']['audit_requested'])
        self.assertEqual(manifest['presentation']['audit_document'], 'audit-report.md')
        self.assertNotIn('## 文笔审计与量化评分', (root / 'references/style-profile.md').read_text())
        code, payload = self.validate(root)
        self.assertEqual(code, 0, payload)

    def test_quoted_profile_title_is_valid_json(self):
        title = '《带"引号"的书》'
        root = self.initialize(title=title)
        manifest = json.loads((root / 'references/source-manifest.json').read_text())
        self.assertEqual(title, manifest['profile_name'])

    def test_missing_requested_audit_fails(self):
        root = self.fill(self.initialize(audit=True))
        (root / 'references/audit-report.md').unlink()
        code, payload = self.validate(root)
        self.assertNotEqual(code, 0)
        self.assertIn('audit-report.md: requested audit file is missing', payload['errors'])

    def test_inline_audit_rejected_after_split(self):
        root = self.fill(self.initialize())
        self.append(root, 'style-profile.md', '## 文笔审计与量化评分\n')
        code, payload = self.validate(root)
        self.assertNotEqual(code, 0)
        self.assertTrue(any('writing and scoring must be separated' in e for e in payload['errors']))

    def test_score_table_in_writing_profile_fails(self):
        root = self.fill(self.initialize())
        self.append(root, 'style-profile.md', '| 综合文笔 | **8.6 / 10** |\n')
        self.assertNotEqual(self.validate(root)[0], 0)

    def test_score_table_in_application_card_fails(self):
        root = self.fill(self.initialize())
        self.append(root, 'application-card.md', '| 综合文笔 | 8.6 / 10 |\n')
        code, payload = self.validate(root)
        self.assertNotEqual(code, 0)
        self.assertTrue(any('application-card.md: writing and scoring' in e for e in payload['errors']))

    def test_audit_placeholders_fail(self):
        root = self.fill(self.initialize(audit=True))
        self.append(root, 'audit-report.md', '{{UNFILLED_AUDIT}}')
        self.assertNotEqual(self.validate(root)[0], 0)

    def test_audit_broken_link_fails(self):
        root = self.fill(self.initialize(audit=True))
        self.append(root, 'audit-report.md', '[missing](does-not-exist.md)')
        self.assertNotEqual(self.validate(root)[0], 0)

    def test_out_of_range_audit_score_fails(self):
        root = self.fill(self.initialize(audit=True))
        path = root / 'references/audit-report.md'
        text = path.read_text().replace('8.0 / 10', '18.0 / 10')
        self.assertIn('18.0 / 10', text)
        path.write_text(text, encoding='utf-8')
        self.assertNotEqual(self.validate(root)[0], 0)

    def test_empty_audit_fails(self):
        root = self.fill(self.initialize(audit=True))
        (root / 'references/audit-report.md').write_text('', encoding='utf-8')
        self.assertNotEqual(self.validate(root)[0], 0)

    def test_source_only_audit_does_not_require_scores(self):
        root = self.fill(self.initialize(audit=True))
        (root / 'references/audit-report.md').write_text('# 来源核查\n\n## 来源与范围\n这次核查仅登记样本范围，不评分。\n', encoding='utf-8')
        code, payload = self.validate(root)
        self.assertEqual(code, 0, payload)

    def test_bad_presentation_is_reported_not_crashed(self):
        root = self.fill(self.initialize())
        path = root / 'references/source-manifest.json'
        manifest = json.loads(path.read_text())
        manifest['presentation'] = []
        path.write_text(json.dumps(manifest))
        self.assertNotEqual(self.validate(root)[0], 0)

    def test_missing_style_is_reported_not_crashed(self):
        errors, warnings = [], []
        sections.validate_style_and_audit(self.base, errors, warnings)
        self.assertIn('style-profile.md: missing writing document', errors)

    def test_missing_one_demonstration_fails_even_with_other_examples(self):
        root = self.fill(self.initialize())
        path = root / 'references/style-profile.md'
        text = path.read_text(encoding='utf-8')
        path.write_text(text.replace('> 测试内容', '>  \n<!-- > 不可见 -->\n~~~\n> 代码\n~~~', 1), encoding='utf-8')
        code, report = self.validate(root)
        self.assertNotEqual(code, 0)
        self.assertEqual(sum('missing example' in e for e in report['errors']), 1)

    def test_missing_all_demonstrations_fails(self):
        root = self.fill(self.initialize())
        path = root / 'references/style-profile.md'
        path.write_text(re.sub(r'(?m)^>.*$', '', path.read_text(encoding='utf-8')), encoding='utf-8')
        code, report = self.validate(root)
        self.assertNotEqual(code, 0)
        self.assertTrue(any('missing example' in e for e in report['errors']))

    def test_ongoing_ending_scope_can_be_short_but_not_empty(self):
        root = self.fill(self.initialize(status='ongoing'))
        path = root / 'references/ending-design.md'
        self.assertNotIn('多层闭环矩阵', path.read_text(encoding='utf-8'))
        self.assertEqual(self.validate(root)[0], 0)
        path.write_text('## 适用状态与证据边界\n\n', encoding='utf-8')
        self.assertNotEqual(self.validate(root)[0], 0)

    def test_complete_ending_still_requires_real_coverage(self):
        root = self.fill(self.initialize(status='complete'))
        path = root / 'references/ending-design.md'
        self.assertIn('多层闭环矩阵', path.read_text(encoding='utf-8'))
        path.write_text('## 适用状态与证据边界\n读到这里。', encoding='utf-8')
        code, report = self.validate(root)
        self.assertNotEqual(code, 0)
        self.assertTrue(any('多层闭环矩阵' in e for e in report['errors']))
        self.assertTrue(any('main ending analysis' in e for e in report['errors']))

    def test_generated_profile_rejects_private_source_paths(self):
        root = self.fill(self.initialize())
        path = root / 'references/source-manifest.json'
        manifest = json.loads(path.read_text(encoding='utf-8'))
        for value in [r'G:\资料\原稿.txt', 'D:/books/demo.txt', '/home/me/demo.txt', 'internal/project.txt']:
            with self.subTest(value=value):
                manifest['source_files'][0]['path'] = value
                path.write_text(json.dumps(manifest), encoding='utf-8')
                self.assertNotEqual(self.validate(root)[0], 0)

    def test_supplemental_document_is_also_checked(self):
        root = self.fill(self.initialize())
        (root / 'references/statistics.md').write_text(r'样本位于C:\Users\someone\原稿.txt', encoding='utf-8')
        self.assertNotEqual(self.validate(root)[0], 0)

    def test_historical_embedded_profiles_still_pass(self):
        for profile in (SKILL / 'profiles').iterdir():
            if not profile.is_dir():
                continue
            with self.subTest(profile=profile.name):
                errors, warnings = [], []
                sections.validate_style_and_audit(profile, errors, warnings)
                self.assertEqual(errors, [])

    def test_series_profile_preserves_volume_boundaries(self):
        profile = SKILL / 'profiles/002-longzu-jiangnan'
        data = json.loads((profile / 'source-manifest.json').read_text(encoding='utf-8'))
        self.assertEqual(data['profile_slug'], profile.name)
        self.assertEqual(data['corpus']['main_volume_count'], 4)
        self.assertEqual(data['corpus']['main_volume_epilogue_count'], 4)
        self.assertNotEqual(data['completion']['status'], 'complete')
        self.assertFalse(data['raw_text_packaged'])
        self.assertIn(profile.name, (SKILL / 'THIRD_PARTY_NOTICES.md').read_text(encoding='utf-8'))

if __name__ == '__main__':
    unittest.main()
