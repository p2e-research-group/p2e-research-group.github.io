"""High-value regressions for linked public international records."""
import copy
import importlib.util
import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools'))
import compare_shared_records as check
import build_ip_portfolio as build

class InternationalRecordsTests(unittest.TestCase):
    def setUp(self):
        self.source = (ROOT / 'ip.html').read_text(encoding='utf-8')
        self.original = check.extract_linked_patents(self.source)

    def test_grants_publications_and_pct_are_counted_separately(self):
        self.assertEqual(len(self.original), 16)
        self.assertEqual(sum(r['stage'] == 'granted' for r in self.original), 6)
        self.assertEqual(sum(r['stage'] == 'pct_published' for r in self.original), 6)
        self.assertEqual(sum(r['stage'] in ('published','allowed') for r in self.original), 4)
        self.assertEqual(next(r for r in self.original if r['publication']=='JP7664667B2')['parent'], '8')
        emulsion_us = [r for r in self.original if r['application'] == '18/699,839']
        self.assertEqual(len(emulsion_us), 1)
        self.assertEqual((emulsion_us[0]['parent'], emulsion_us[0]['publication'], emulsion_us[0]['aliases']),
                         ('8', 'US12826965B2', 'US20250113656A1'))

    def test_domestic_record_numbers_order_and_registered_titles_survive(self):
        data = check.extract_patents(self.source)
        self.assertEqual([r['number'] for r in data], list(range(1,24)))
        self.assertEqual(data[10]['registration'], '103029668')
        self.assertEqual(data[11]['registration'], '103040665')
        self.assertEqual([r['status_en'] for r in data], ['Granted'] * 12 + ['Published'] * 11)
        expected_apps = ['1020240108551', '1020180098144', '1020200096553',
                         '1020220161616', '1020230042123', '1020230052876',
                         '1020230127347', '1020240032733']
        self.assertEqual([r['application'] for r in data[11:19]], expected_apps)
        for publication, parent in [('WO2026038778A1', '12'), ('WO2024117507A1', '15'),
                                    ('WO2025188145A1', '19')]:
            self.assertEqual(next(r for r in self.original if r['publication'] == publication)['parent'], parent)

    def test_renumbering_preserves_existing_invention_bookmarks(self):
        root = check.Document(self.source).root
        for old, current in [(19, 12), *[(n, n + 1) for n in range(12, 19)]]:
            row = check.one((e for e in root.elements() if e.attrs.get('id') == f'patent-{old}'), 'bookmark')
            self.assertEqual(check.one(check.by_class(row, 'no'), 'number').text(), str(current))
        data = build.load_data(ROOT)
        self.assertEqual(build.render(self.source, data), self.source)

    def test_missing_and_changed_foreign_record_are_detected(self):
        old = dict(patents=[],linked_patents=self.original,publications=[],center={'ko':'x','en':'x'})
        new = copy.deepcopy(old)
        new['linked_patents'].pop()
        self.assertTrue(check.compare(old,new))
        new = copy.deepcopy(old)
        new['linked_patents'][0]['evidence_url'] += '?changed'
        self.assertTrue(check.compare(old,new))

    def test_foreign_record_cannot_move_to_another_domestic_parent(self):
        changed=self.source.replace('data-parent="2"','data-parent="3"',1)
        with self.assertRaises(check.ExtractionError):
            check.extract_linked_patents(changed)

    def test_pct_cannot_be_reclassified_as_a_grant(self):
        changed=self.source.replace('data-stage="pct_published"','data-stage="granted"',1)
        with self.assertRaises(check.ExtractionError):
            check.extract_linked_patents(changed)

    def test_visible_identifiers_and_statuses_cannot_disagree_with_data(self):
        for old,new in [('>US11674720B2</a>','>US99999999B2</a>'),('class="ip-stage granted"><span class="lang-en">Granted', 'class="ip-stage granted"><span class="lang-en">Published')]:
            with self.subTest(old=old), self.assertRaises(check.ExtractionError):
                check.extract_linked_patents(self.source.replace(old,new,1))

    def test_duplicate_application_is_rejected(self):
        item=next(iter(check.by_class(check.Document(self.source).root,'ip-linked-record')))
        start=self.source.index('<li class="ip-linked-record"')
        end=self.source.index('</li>',start)+5
        changed=self.source[:end]+self.source[start:end]+self.source[end:]
        with self.assertRaises(check.ExtractionError):
            check.extract_linked_patents(changed)

    def test_static_render_is_idempotent_and_data_drift_is_detected(self):
        data=build.load_data(ROOT)
        self.assertEqual(build.render(self.source,data),self.source)
        data['records'][0]['publication']='US99999999B2'
        self.assertNotEqual(build.render(self.source,data),self.source)

    def test_historical_html_without_foreign_records_still_extracts(self):
        fixture=json.loads((ROOT/'tools/tests/fixtures/shared-records-20261014.json').read_text(encoding='utf-8'))
        self.assertEqual(check.extract_records(fixture['pages'])['linked_patents'],[])


class InternationalDisplayTests(unittest.TestCase):
    @staticmethod
    def page(bilingual, aliases=True):
        # Both sites share the value after the translated field labels.
        def label(ko, en):
            korean = f'<span class="lang-ko">{ko}</span>' if bilingual else ''
            return korean + f'<span class="lang-en">{en}</span>'

        related = label('관련 공개번호: ', 'Related publications: ') + 'EP3737895A1, EP3737895A4'
        return f'''<html lang="{'ko' if bilingual else 'en'}"><table><tr><td class="no">2</td><td><ul>
          <li class="ip-linked-record" data-parent="2" data-jurisdiction="EP"
              data-application="19738376.3" data-publication="EP3737895B1"
              data-aliases="{'EP3737895A1|EP3737895A4' if aliases else ''}"
              data-stage="granted" data-event-date="2026-08-12">
            <span class="ip-stage granted">{label('등록공보', 'Granted')}</span>
            <a class="ip-publication" href="https://example.org/patent">EP3737895B1</a>
            <small>{label('출원: ', 'Application: ')}19738376.3</small>
            <small>{label('공보 발행: ', 'Publication: ')}<time datetime="2026-08-12">2026-08-12</time></small>
            {f'<small>{related}</small>' if aliases else ''}
            <a class="ip-source" href="https://example.org/source">Source record</a>
          </li></ul></td></tr></table></html>'''

    def test_both_layouts_with_and_without_related_publications(self):
        for aliases in (True, False):
            en = check.extract_linked_patents(self.page(False, aliases))
            ko_en = check.extract_linked_patents(self.page(True, aliases))
            self.assertEqual(en, ko_en)
            self.assertEqual(en[0]['aliases'], 'EP3737895A1|EP3737895A4' if aliases else '')

    def test_spacing_does_not_change_the_shared_values(self):
        source = self.page(True)
        wrapped = source.replace('EP3737895A1, EP3737895A4', 'EP3737895A1,\n  EP3737895A4')
        self.assertEqual(check.extract_linked_patents(wrapped), check.extract_linked_patents(source))

    def test_changed_or_missing_visible_values(self):
        for bilingual in (False, True):
            source = self.page(bilingual)
            for old, new in (
                ('19738376.3</small>', '19738376.4</small>'),
                ('19738376.3</small>', '</small>'),
                ('EP3737895A1, EP3737895A4', 'EP3737895A1, EP3737895A2'),
                ('EP3737895A1, EP3737895A4', 'EP3737895A1'),
                ('EP3737895A1, EP3737895A4', 'EP3737895A1, EP3737895A1'),
                ('EP3737895A1, EP3737895A4', 'EP3737895A4, EP3737895A1'),
                ('>2026-08-12</time>', '>2026-08-13</time>'),
                ('>2026-08-12</time>', '></time>'),
                ('<time datetime=', '<time hidden datetime='),
                ('<time datetime="2026-08-12">2026-08-12</time>', '2026-08-12'),
                ('datetime="2026-08-12"', 'datetime="2026-08-13"'),
                ('datetime="2026-08-12"', ''),
                ('datetime="2026-08-12"', 'datetime="2026-08-13" datetime="2026-08-12"'),
            ):
                with self.subTest(bilingual=bilingual, old=old, new=new):
                    self.assertEqual(source.count(old), 1)
                    with self.assertRaises(check.ExtractionError):
                        check.extract_linked_patents(source.replace(old, new))

    def test_missing_or_duplicate_display_fields(self):
        for bilingual in (False, True):
            source = self.page(bilingual)
            fields = re.findall(r'<small>.*?</small>', source)
            self.assertEqual(len(fields), 3)
            for field in fields:
                for copies in (0, 2):
                    with self.subTest(bilingual=bilingual, field=field, copies=copies):
                        with self.assertRaises(check.ExtractionError):
                            check.extract_linked_patents(source.replace(field, field * copies))

    def test_unexpected_aliases_and_duplicate_time(self):
        for bilingual in (False, True):
            source = self.page(bilingual)
            with self.subTest(bilingual=bilingual, field='aliases'), self.assertRaises(check.ExtractionError):
                check.extract_linked_patents(source.replace('EP3737895A1|EP3737895A4', ''))
            with self.subTest(bilingual=bilingual, field='time'), self.assertRaises(check.ExtractionError):
                check.extract_linked_patents(source.replace('</li>', '<time datetime="2026-08-12"></time></li>'))

    def test_ambiguous_source_attributes(self):
        source = self.page(False)
        for attr in ('data-application', 'data-aliases', 'data-event-date'):
            with self.subTest(attr=attr), self.assertRaises(check.ExtractionError):
                check.extract_linked_patents(source.replace(attr + '=', f'{attr}="other" {attr}='))


if __name__ == '__main__':
    unittest.main()
