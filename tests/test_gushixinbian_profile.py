"""Regression guards for the eight-story, full-reading, writing-first profile.

Check documentary scope and locator consistency without redistributing source text.
"""
from pathlib import Path
import hashlib
import json
import re
import unicodedata
import unittest

ROOT=Path(__file__).resolve().parents[1]
SKILL=ROOT/'skills/writer-novel-style-distiller'
PROFILE=SKILL/'profiles/001-gushixinbian-luxun'
TITLES=['补天','奔月','理水','采薇','铸剑','出关','非攻','起死']

def sha(text):
    return hashlib.sha256(text.encode('utf-8')).hexdigest()

class GushixinbianFullReadingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.m=json.loads((PROFILE/'source-manifest.json').read_text(encoding='utf-8'))
        cls.i=json.loads((PROFILE/'evidence-index.json').read_text(encoding='utf-8'))
        cls.units=cls.m['sampling']['units']
        cls.style=(PROFILE/'style-profile.md').read_text(encoding='utf-8')

    def test_scope_is_exactly_eight_stories(self):
        self.assertEqual(self.m['corpus']['scope'],['故事新编'])
        self.assertEqual(self.m['sampling']['full_close_read_titles'],TITLES)
        self.assertEqual(self.m['corpus']['unit_count'],8)
        self.assertTrue(self.m['corpus']['full_text_covered'])
        self.assertEqual(self.m['sampling']['partial_close_read_titles'],[])
        self.assertEqual(self.m['sampling']['indexed_not_close_read_titles'],[])

    def test_source_fingerprint_and_full_count(self):
        self.assertEqual(self.i['source_sha256'],self.m['source_files'][0]['sha256'])
        self.assertRegex(self.i['source_sha256'],r'^[a-f0-9]{64}$')
        self.assertEqual(self.m['sampling']['close_read_nonspace_characters'],53780)
        self.assertEqual(sum(u['read_nonspace_characters'] for u in self.units),53780)
        self.assertEqual(self.m['corpus_populations']['combined_read']['nonspace_characters'],54853)

    def test_reading_intervals_are_ordered_and_nonoverlapping(self):
        self.assertEqual([u['title'] for u in self.units], TITLES)
        start, limit = self.m['source_files'][0]['selected_range']
        batches = set()
        for unit in self.units:
            with self.subTest(title=unit['title']):
                lines = unit['read_source_lines']
                self.assertEqual(unit['status'], 'full_clean_body_read')
                self.assertEqual(lines, sorted(set(lines)))
                self.assertGreater(lines[0], start)
                self.assertLessEqual(lines[-1], limit)
                self.assertEqual((lines[0], lines[-1]), (unit['first_body_line'], unit['last_body_line']))
                batches.update(unit['read_batch_ids'])
                start = lines[-1]
        self.assertEqual(batches, set(range(2, 13)))

    def test_evidence_hashes_and_membership(self):
        self.assertEqual(len(self.i['fiction_evidence']),39)
        self.assertEqual(len(self.i['companion_evidence']),1)
        records=self.i['fiction_evidence']+self.i['companion_evidence']
        self.assertEqual(len(records),len({e['id'] for e in records}))
        read_lines={u['title']:set(u['read_source_lines']) for u in
                    self.m['sampling']['units']+self.m['author_context_units']}
        for e in self.i['fiction_evidence']+self.i['companion_evidence']:
            with self.subTest(id=e['id']):
                a,b=e['source_line_range']
                self.assertRegex(e['raw_range_sha256'], r'^[a-f0-9]{64}$')
                self.assertRegex(e['clean_evidence_sha256'], r'^[a-f0-9]{64}$')
                ranges=e.get('source_line_ranges', [e['source_line_range']])
                self.assertEqual([ranges[0][0],ranges[-1][1]],[a,b])
                keys=[n for first,last in ranges for n in range(first,last+1)
                      if n in read_lines[e['title']]]
                self.assertTrue(keys)
                self.assertEqual(sorted(set(keys)),keys)
                self.assertEqual(keys,e['kept_source_lines'])
                self.assertTrue(all(a<=n<=b for n in e['kept_source_lines']))
        self.assertEqual({e['title'] for e in self.i['fiction_evidence']},set(TITLES))
        self.assertTrue(all(e['population']=='primary_body' for e in self.i['fiction_evidence']))

    def test_all_eight_endings_are_present_and_registered(self):
        completion=self.m['completion']
        self.assertEqual(completion['status'],'complete')
        self.assertEqual(completion['scope'],'selected_eight_story_collection')
        self.assertTrue(completion['coverage']['main_ending_analyzed'])
        self.assertTrue(completion['coverage']['epilogue_analyzed'])
        ends=completion['main_ending_units'];self.assertEqual(len(ends),8)
        index={e['id']:e for e in self.i['fiction_evidence']}
        text=(PROFILE/'ending-design.md').read_text(encoding='utf-8')
        for e,u in zip(ends,self.units):
            self.assertEqual(e['title'],u['title'])
            self.assertEqual(e['ending_source_line'],max(u['read_source_lines']))
            self.assertIn(e['ending_source_line'],index[e['evidence_id']]['kept_source_lines'])
            self.assertEqual(index[e['evidence_id']]['title'],u['title'])
            self.assertIn('| '+u['title']+' |',text)
            self.assertIn('《'+u['title']+'》',text)
        self.assertTrue(set(completion['epilogue_units']) <= set(index))

    def test_author_context_not_fiction_or_extra(self):
        self.assertEqual(self.i['companion_evidence'][0]['population'],'author_context')
        context=self.m['author_context_units'][0]
        self.assertEqual(context['evidence_id'],self.i['companion_evidence'][0]['id'])
        self.assertEqual([context['evidence_id']],self.m['completion']['author_context_units'])
        self.assertFalse(context['fiction_canon'])
        self.assertEqual(context['title'],'故事新编·序言')
        self.assertEqual(context['read_nonspace_characters'],1073)
        self.assertEqual(context['read_batch_ids'],[1])
        self.assertFalse(self.m['completion']['extras_present'])
        self.assertIsNone(self.m['protagonist']['name'])

    def test_masks_and_input_limitations_not_hidden(self):
        self.assertEqual(self.m['corpus']['mask_characters'],16)
        self.assertEqual(self.m['corpus']['mask_runs'],7)
        self.assertIn('未猜补',(PROFILE/'README.md').read_text(encoding='utf-8'))
        self.assertIn('转写',(PROFILE/'evidence-ledger.md').read_text(encoding='utf-8'))
        self.assertFalse(self.m['raw_text_packaged'])

    def test_writing_features_have_original_examples_and_evidence(self):
        features=re.split(r'^### ',self.style,flags=re.M)[1:]
        self.assertEqual(len(features),29)
        self.assertEqual(self.m['presentation']['style_features'],len(features))
        self.assertTrue(all(re.search(r'^> .+',f,re.M) for f in features))
        headings=re.findall(r'^### (.+)$',self.style,re.M)
        self.assertEqual(headings,[e['heading'] for e in self.i['feature_evidence']])
        valid={e['id'] for e in self.i['fiction_evidence']}
        self.assertTrue(all(e['evidence_ids'] and set(e['evidence_ids'])<=valid for e in self.i['feature_evidence']))
        self.assertIn('以下例句均为原创写法演示',self.style)

    def test_single_profile_keeps_both_core_paragraphs(self):
        core=self.style.split('## 一句话核心文风\n',1)[1].split('\n## ',1)[0]
        variants=re.findall(r'(?m)^\*\*(整合版|原版)\*\*\n\n([^\n]+)',core)
        self.assertEqual([v[0] for v in variants],['整合版','原版'])
        self.assertNotEqual(variants[0][1],variants[1][1])
        self.assertEqual(sha(variants[1][1]),'08302a6cc6710d15a8421d7e1bfa03fbccde6e1eb2fb80b01dbe6e6c8eec30cb')
        self.assertEqual(self.style.count(variants[1][1]),1)

    def test_integrated_reading_and_close_reading_evidence(self):
        current=self.m['sampling']['close_read_units']
        previous=self.m['sampling']['units']
        self.assertEqual([x['title'] for x in current],TITLES)
        for new,old in zip(current,previous):
            self.assertEqual(new['sha256'],old['sha256_clean'])
            self.assertEqual(new['characters'],old['read_nonspace_characters'])
            self.assertEqual(new['paragraphs'],len(old['read_source_lines']))
        self.assertEqual(sum(x['paragraphs'] for x in current),938)
        self.assertEqual(sum(x['characters'] for x in current),53780)
        by_heading={x['heading']:x['evidence_ids'] for x in self.i['feature_evidence']}
        spans={x['id']:set(x['kept_source_lines']) for x in self.i['fiction_evidence']}
        for title,ref,locators,phrase in [
            ('各打了两个大呵欠','C05',{3805,3808,3822,3823},'两个大呵欠'),
            ('墙上的七件兵器','B05',{3657,3658,3726,3727},'彤弓，彤矢，卢弓，卢矢，弩机，长剑，短剑'),
        ]:
            self.assertIn(ref,by_heading[title])
            self.assertTrue(locators <= spans[ref])
            section=self.style.split('### '+title+'\n',1)[1].split('\n### ',1)[0]
            self.assertEqual(section.count(phrase),2)
        self.assertIn('挤进了一个极小的人', self.style)
        self.assertEqual(self.style.count('牛的左角是短的。'),1)

    def test_standalone_humor_and_card_link(self):
        section=self.style.split('## 幽默写法\n',1)[1].split('\n## ',1)[0]
        count=len(re.findall(r'^### ',section,re.M))
        self.assertEqual(count,5)
        self.assertEqual(count,self.m['presentation']['humor_features'])
        self.assertIn('(style-profile.md#幽默写法)',(PROFILE/'application-card.md').read_text(encoding='utf-8'))

    def test_original_example_groups_match_inventory(self):
        groups=re.findall(r'(?:^>.*(?:\n|$))+',self.style,re.M)
        self.assertEqual(len(groups),30)
        self.assertEqual(len(groups),self.m['presentation']['example_groups'])

    def test_scoring_and_unrun_validation_remain_separate(self):
        self.assertFalse((PROFILE/'audit-report.md').exists())
        self.assertFalse(self.m['presentation']['audit_requested'])
        self.assertIsNone(self.m['analysis']['prose_score'])
        self.assertIsNone(self.m['analysis']['humor_score'])
        self.assertFalse(self.m['independent_blind_review'])
        self.assertIn('NOT_RUN',(PROFILE/'FIDELITY.md').read_text(encoding='utf-8'))
        for name in ['style-profile.md','application-card.md']:
            text=(PROFILE/name).read_text(encoding='utf-8')
            self.assertNotIn('## 文笔审计与量化评分',text)
            self.assertIsNone(re.search(r'\|[^\n]*\b\d+(?:\.\d+)?\s*/\s*10\s*\|',text))

    def test_public_file_boundary_and_links(self):
        for p in PROFILE.iterdir():
            with self.subTest(file=p.name):
                self.assertTrue(p.is_file())
                self.assertIn(p.suffix,{'.md','.json'})
                text=p.read_text(encoding='utf-8')
                self.assertNotRegex(text,r'/storage/emulated/|/sdcard/|/root/|ghp_[A-Za-z0-9_]+')
                self.assertNotRegex(text,r'\{\{[^{}]+\}\}|\bTODO\b|\bTBD\b')
                self.assertNotIn('\ufffd',text)
                if p.suffix=='.md':
                    for target in re.findall(r'\[[^\]]+\]\(([^)]+)\)',text):
                        self.assertNotIn('://',target)
                        path,_,anchor=target.partition('#')
                        linked=p.parent/path if path else p
                        self.assertTrue(linked.is_file(),target)
                        if anchor:
                            headings=re.findall(r'(?m)^#{1,6} (.+)$',linked.read_text(encoding='utf-8'))
                            slugs={''.join(c for c in h.lower().replace(' ','-')
                                           if c in '-_' or unicodedata.category(c)[0] in 'LNM')
                                   for h in headings}
                            self.assertIn(anchor,slugs,target)
        self.assertEqual(len(list(PROFILE.iterdir())),11)
        self.assertTrue((PROFILE/'statistics.md').is_file())

    def test_catalog_and_notices_register_new_scoped_profile(self):
        for p in [SKILL/'profiles/CATALOG.md',SKILL/'THIRD_PARTY_NOTICES.md']:
            self.assertIn('001-gushixinbian-luxun',p.read_text(encoding='utf-8'))
        self.assertFalse((SKILL/'profiles/writer-sample-style-luxun-fiction').exists())

if __name__=='__main__':
    unittest.main()
