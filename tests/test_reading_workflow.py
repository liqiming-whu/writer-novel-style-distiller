"""Synthetic sources only. Exercise the public CLI and selection behavior."""
from __future__ import annotations

import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1] / 'skills/writer-novel-style-distiller'
SCRIPTS = SKILL / "scripts"
sys.path.insert(0, str(SCRIPTS))
import ingest_novel as ingest
from measure_style import read_unit


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


class IsolationAndSampling(unittest.TestCase):
    def test_independent_entrypoints_do_not_expose_catalog_entries(self):
        catalog = (SKILL / 'profiles/CATALOG.md').read_text(encoding='utf-8')
        shared = [SKILL / 'SKILL.md', *SKILL.glob('references/*.md'), *SKILL.glob('templates/*.md')]
        self.assertIn('profiles/CATALOG.md', shared[0].read_text(encoding='utf-8'))
        for profile in (SKILL / 'profiles').glob('[0-9][0-9][0-9]-*'):
            self.assertIn(profile.name, catalog)
            row = next(line for line in catalog.splitlines() if profile.name in line)
            titles = re.findall('《[^》]+》', row)
            for doc in shared:
                text = doc.read_text(encoding='utf-8')
                for identifier in [profile.name, *titles]:
                    self.assertNotIn(identifier, text, doc.name)

    def test_encoding_reports_bom_only_when_present(self):
        for encoding in ("utf-8", "utf-8-sig", "utf-16", "gb18030"):
            with self.subTest(encoding=encoding):
                self.assertEqual(ingest.decode_bytes("来信".encode(encoding)), ("来信", encoding))

    def test_stacked_headers_merge_but_short_prose_is_preserved(self):
        text = '第29章\n天青\n第二十九章\n他回头。\n第三十章\n再见。\n第30章\n重逢。'
        units, mode, warnings = ingest.split_units(text)
        self.assertEqual(mode, 'chapter')
        self.assertEqual(len(units), 3)
        self.assertIn('天青', units[0]['title'])
        self.assertEqual([u['text'] for u in units], ['他回头。', '再见。', '重逢。'])
        self.assertTrue(any('merged' in w for w in warnings))

    def test_standalone_extra_after_nonempty_chapter_and_numbered_label(self):
        units, _, _ = ingest.split_units('第一章\n我来了。\n番外一\n下雪。\n第二章 终\n雨停。\n第三章\n作者后记\n说明。')
        self.assertEqual([u['kind'] for u in units], ['chapter', 'extra', 'finale', 'author_afterword'])
        self.assertEqual(units[-1]['text'], '说明。')

    def test_sampling_uses_rates_not_raw_totals(self):
        units = [{'kind': 'chapter', 'text': '街上人多。' * 120} for _ in range(48)]
        units[2]['text'] = '“' + '雨' * 900 + '”' + '？' * 150 + '天' * 9000
        units[7]['text'] = '“' + '风' * 520 + '”'
        units[9]['text'] = '！' * 110 + '雪' * 450
        units[10].update(text='“' + '？' * 12000 + '”', pending_repeats=True)
        plan = ingest.build_sample_plan(units)
        hits = {r["unit_index"]: r["reason"] for r in plan}
        self.assertIn('longest unit', hits[3])
        self.assertIn('dialogue-heavy', hits[8])
        self.assertIn('punctuation-density', hits[10])
        self.assertTrue(any('near median' in r for r in hits.values()))
        self.assertNotIn(11, hits)

    def test_required_units_not_displaced_by_trailing_extras(self):
        kinds = ['chapter'] * 24 + ['extra'] * 6 + ['author_afterword']
        units = [dict(kind=k, text='示例') for k in kinds]
        plan = ingest.build_sample_plan(units, limit=2, completion_status='complete')
        picked = {r['unit_index'] for r in plan}
        self.assertTrue(set(range(23, 32)) <= picked)
        self.assertIn(1, picked)

    def test_overlap_must_leave_room_for_new_text(self):
        for size, overlap in [(10, 10), (0, 0), (20, -1)]:
            with self.assertRaises(ValueError):
                ingest.split_units('文字', size, overlap)


class ReadingCLI(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.source = self.base / '原稿.txt'
        self.work = self.base / 'work'

    def cli(self, script, *args, ok=True):
        result = subprocess.run([sys.executable, '-X', 'utf8', '-B', str(SCRIPTS / (script + '.py')),
                                 *map(str, args)], capture_output=True, encoding='utf-8')
        self.assertEqual(result.returncode == 0, ok, result.stderr + result.stdout)
        self.assertNotIn('Traceback', result.stderr)
        return result.stdout if ok else result.stderr

    def ingest(self, *args, work=None):
        out = work or self.work
        self.cli('ingest_novel', self.source, *args, '--output', out)
        return read_json(out / 'source-manifest.json')

    def test_completion_does_not_certify_structure_or_reading(self):
        self.source.write_text('书前文字。\n第一章\n有风。\n第2章\n中秋番外\n有人来。'
                               '\n第三章\n终\n回家。\n第4章\n第二天\n收到信。', encoding='utf-8')
        m = self.ingest('--completion-status', 'complete', '--completion-basis', 'user_explicit')
        c = m['completion']
        self.assertTrue(m['corpus']['provided_file_read_to_eof'])
        self.assertFalse(m['corpus']['retained_body_fully_measured'])
        self.assertFalse(m['corpus']['full_text_covered'])
        self.assertTrue(m['sampling']['planned_units'])
        self.assertEqual(m['sampling']['close_read_units'], [])
        self.assertIsNone(c['extras_present'])
        self.assertIsNone(c['main_ending_present'])
        self.assertFalse(c['coverage']['extras_checked'])
        self.assertEqual(c['candidates']['main_ending'][0]['unit_index'], 4)
        self.assertEqual(c['candidates']['extra'][0]['unit_index'], 3)
        self.assertEqual(c['candidates']['after_finale'][0]['unit_index'], 5)
        self.assertEqual(c['candidates']['after_finale'][0]['subtitle_candidate'], '第二天')
        self.assertIn('第二天', (self.work / 'units/unit-0005.txt').read_text(encoding='utf-8'))

    def test_windows_keep_context_only_for_reading(self):
        self.source.write_text('甲' * 5798 + '开门' + '乙' * 6200, encoding='utf-8')
        m = self.ingest()
        self.assertEqual(m['corpus']['effective_characters'], 12000)
        self.assertIn('开门', (self.work / 'units/unit-0002.txt').read_text(encoding='utf-8'))
        stats = json.loads(self.cli('measure_style', '--workdir', self.work))
        self.assertEqual(stats['characters'], 12000)
        self.assertEqual(len(self.cli('trace_passages', '--workdir', self.work, '--find', '开门').splitlines()), 1)
        m = read_json(self.work / 'source-manifest.json')
        self.assertTrue(m['corpus']['retained_body_fully_measured'])
        self.assertFalse(m['corpus']['full_text_covered'])
        self.assertFalse(m['sampling']['close_read_units'])

    def test_changed_unit_cannot_be_reported_as_measured(self):
        self.source.write_text("正文。" * 81, encoding='utf-8')
        self.ingest()
        unit = self.work / 'units/unit-0001.txt'
        unit.write_text(unit.read_text(encoding='utf-8') + '误写', encoding='utf-8')
        self.cli('measure_style', '--workdir', self.work, ok=False)
        self.assertFalse(read_json(self.work / 'source-manifest.json')['corpus']['retained_body_fully_measured'])

    def test_review_removes_only_confirmed_copies_and_preserves_tail(self):
        block = ''.join(f'这是第{i}段。\n' for i in range(147))
        original = '第一章\n去看花。\n第二章\n日落。\n' + block * 8 + '只出现一次的结尾。'
        self.source.write_text(original, encoding='utf-8')
        m = self.ingest()
        item, = m['repeat_reviews']
        self.assertEqual((item['block_paragraphs'], item['copies']), (147, 8))
        self.assertEqual(item['redundant_characters'], 7 * ingest.effective_chars(block))
        self.assertTrue(m['corpus']['pending_repeat_review'])
        stats = json.loads(self.cli('measure_style', '--workdir', self.work))
        self.assertTrue(stats['warnings'])
        self.assertEqual(stats['characters'], m['corpus']['effective_characters'])
        kept = self.ingest('--keep-repeat', item['id'], work=self.base/'keep')
        self.assertFalse(kept['corpus']['pending_repeat_review'])
        self.assertEqual(kept['corpus']['effective_characters'], stats['characters'])
        out = self.base/'reviewed'
        cleaned = self.ingest('--remove-repeat', item['id'], work=out)
        self.assertEqual(cleaned['corpus']['effective_characters'], stats['characters'] - item['redundant_characters'])
        meta = json.loads((out / 'chapters.jsonl').read_text(encoding='utf-8').splitlines()[-1])
        self.assertEqual(read_unit(out, meta), '日落。\n' + block + '只出现一次的结尾。')
        self.assertEqual(self.source.read_text(encoding='utf-8'), original)
        self.source.write_text(original + '变更', encoding='utf-8')
        self.cli('ingest_novel', self.source, '--output', self.base/'stale', '--remove-repeat', item['id'], ok=False)
        self.assertFalse((self.base/'stale').exists())

    def test_trace_can_cross_chapters_but_not_sources(self):
        self.source.write_text('第1章\n出门。\n开门。\n第2章\n落了雨。\n收伞。', encoding='utf-8')
        other = self.base / '另一册.txt'
        other.write_text('不应越过此处。', encoding='utf-8')
        self.ingest(other)
        hits = self.cli('trace_passages', '--workdir', self.work, '--find', '开门', '--find', '收伞')
        self.assertNotIn('开门', hits)
        self.assertEqual(len(hits.splitlines()), 2)
        rows = self.cli('trace_passages', '--workdir', self.work, '--at', '1:2', '--at', '2:1',
                        '--before', 1, '--after', 8, '--show-text')
        self.assertEqual([json.loads(line)['text'] for line in rows.splitlines()],
                         ['出门。', '开门。', '落了雨。', '收伞。'])
        self.cli('trace_passages', '--workdir', self.work, '--at', '8:4', ok=False)


if __name__ == '__main__':
    unittest.main()
