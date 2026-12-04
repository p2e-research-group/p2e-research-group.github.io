"""Regression coverage for the public member/advisor/alumni boundaries."""
from pathlib import Path
import re
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from validate_public_site import ALUMNI_NOTICE, NAMED_COLLABORATORS, validate_people_sections


class PeopleSectionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = (ROOT / "people.html").read_text(encoding="utf-8")
        cls.advisors = re.search(r'<section[^>]*id="advisors"[^>]*>.*?</section>', cls.source, re.S)[0]
        cls.advisor_card = re.search(r'<article class="advisor-card">.*?</article>', cls.source, re.S)[0]
        cls.alumni = re.search(r'<section[^>]*id="alumni"[^>]*>.*?</section>', cls.source, re.S)[0]

    def assert_invalid(self, source, message):
        self.assertTrue(any(message in error for error in validate_people_sections(source)))

    def test_current_page_has_three_current_members_one_advisor_and_no_alumni_records(self):
        self.assertEqual(validate_people_sections(self.source), [])

    def test_advisor_section_and_single_card_are_required(self):
        for source in (self.source.replace(self.advisors, ""),
                       self.source.replace(self.advisors, self.advisors * 2),
                       self.source.replace(self.advisor_card, self.advisor_card * 2),
                       self.source.replace('class="advisor-card"', 'class="unclassified-card"'),
                       self.source.replace('id="advisors"', 'id="former-advisors"')):
            with self.subTest(source=source[-120:]):
                self.assert_invalid(source, "advisor")

    def test_approved_advisor_identity_and_role_cannot_be_reassigned(self):
        for old, new in (("<h3>Kyoungrok Kim</h3>", "<h3>Another person</h3>"),
                         ("Process Engineering Advisor", "Current researcher")):
            with self.subTest(new=new):
                self.assert_invalid(self.source.replace(old, new), "advisor identity or role")
        duplicated = self.source.replace("</main>", "<p>Kyoungrok Kim</p></main>")
        self.assert_invalid(duplicated, "outside approved advisor profile: Kyoungrok Kim")
        misplaced = self.source.replace("<h3>Chaerim Min</h3>", "<h3>Kyoungrok Kim</h3>")
        self.assert_invalid(misplaced, "outside approved advisor profile: Kyoungrok Kim")

    def test_other_collaborators_remain_restricted_even_inside_the_advisor_card(self):
        for name in NAMED_COLLABORATORS:
            if name == "Kyoungrok Kim":
                continue
            for source in (self.source.replace("</main>", f"<p>{name}</p></main>"),
                           self.source.replace('<div class="advisor-copy">',
                                               f'<div class="advisor-copy"><p>{name}</p>')):
                with self.subTest(name=name):
                    self.assert_invalid(source, f"outside approved advisor profile: {name}")

    def test_alumni_is_an_empty_section_until_records_are_approved(self):
        for source in (self.source.replace(self.alumni, ""),
                       self.source.replace(self.alumni, self.alumni * 2),
                       self.source.replace(ALUMNI_NOTICE, "Example employer — upcoming appointment"),
                       self.source.replace(ALUMNI_NOTICE, ALUMNI_NOTICE + "<article>Example person</article>"),
                       self.source.replace("</main>", '<article class="alumni-card">Example person</article></main>'),
                       self.source.replace('class="alumni-empty"', 'class="alumni-card"')):
            with self.subTest(source=source[-120:]):
                self.assert_invalid(source, "alumni")

    def test_current_member_count_is_preserved(self):
        source = self.source.replace('class="researcher-card"', 'class="alumni-card"', 1)
        self.assert_invalid(source, "exactly three researcher cards")

    def test_people_navigation_keeps_all_four_sections_in_order(self):
        for old, new in (('href="#advisors"', 'href="#pi"'),
                         ('<a href="#alumni">Alumni</a>', "")):
            with self.subTest(old=old):
                self.assert_invalid(self.source.replace(old, new), "page navigation")


if __name__ == "__main__":
    unittest.main()
