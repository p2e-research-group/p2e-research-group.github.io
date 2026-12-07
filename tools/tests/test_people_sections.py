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
        cls.cards = re.findall(r'<article class="advisor-card">.*?</article>', cls.advisors, re.S)
        cls.members = re.search(r'<section[^>]*id="researchers"[^>]*>.*?</section>', cls.source, re.S)[0]
        cls.member_cards = re.findall(r'<article class="researcher-card">.*?</article>', cls.members, re.S)
        cls.cheon = cls.member_cards[-1]
        cls.co_supervision = '<span class="member-supervision">(co-supervised by Dr. Kiwoong Kim)</span>'
        cls.alumni = re.search(r'<section[^>]*id="alumni"[^>]*>.*?</section>', cls.source, re.S)[0]

    def assert_invalid(self, source, message):
        self.assertTrue(any(message in error for error in validate_people_sections(source)))

    def test_current_page_has_four_current_members_two_advisors_and_no_alumni_records(self):
        self.assertEqual(validate_people_sections(self.source), [])

    def test_advisor_section_and_two_cards_are_required(self):
        for source in (self.source.replace(self.advisors, ""),
                       self.source.replace(self.advisors, self.advisors * 2),
                       self.source.replace(self.cards[0], self.cards[0] * 2),
                       self.source.replace('class="advisor-card"', 'class="unclassified-card"'),
                       self.source.replace('id="advisors"', 'id="former-advisors"')):
            with self.subTest(source=source[-120:]):
                self.assert_invalid(source, "advisor")

    def test_approved_advisor_identity_and_role_cannot_be_reassigned(self):
        for card in self.cards:
            name = re.search(r"<h3>(.*?)</h3>", card)[1]
            for old, new in ((name, "Other advisor"),
                             ("Research &amp; Engineering Advisor", "Research Collaborator")):
                with self.subTest(name=name, old=old):
                    self.assert_invalid(self.source.replace(card, card.replace(old, new)), "advisor identity or role")

    def test_each_card_is_required_and_cannot_duplicate_the_other(self):
        first, second = self.cards
        for card, other in ((first, second), (second, first)):
            self.assert_invalid(self.source.replace(card, ""), "expected two advisor cards")
            self.assert_invalid(self.source.replace(card, other), "advisor identity or role")
        swapped = self.source.replace(first, "SWAP").replace(second, first).replace("SWAP", second)
        self.assert_invalid(swapped, "advisor identity or role")

    def test_names_are_allowed_only_inside_their_approved_profile(self):
        for card, name in zip(self.cards, ("Kyoungrok Kim", "Dowan Kim")):
            for marker in ("</main>", "<h3>Chaerim Min</h3>", ALUMNI_NOTICE):
                duplicated = self.source.replace(marker, marker + f"<p>{name}</p>")
                self.assert_invalid(duplicated, f"outside approved people profile: {name}")
                moved = self.source.replace(card, "").replace(marker, marker + card)
                self.assert_invalid(moved, "advisor")

    def test_advisor_labels_cannot_revert_to_collaborators(self):
        for old in ("Research &amp; Engineering Advisors</h2>", ">Advisors</a>"):
            self.assert_invalid(self.source.replace(old, old.replace("Advisors", "Advisors &amp; Collaborators")), "advisor")

    def test_other_collaborators_remain_restricted_even_inside_the_advisor_card(self):
        for name in NAMED_COLLABORATORS:
            if name in ("Kyoungrok Kim", "Dowan Kim"):
                continue
            for source in (self.source.replace("</main>", f"<p>{name}</p></main>"),
                           self.source.replace('<div class="advisor-copy">',
                                               f'<div class="advisor-copy"><p>{name}</p>')):
                with self.subTest(name=name):
                    self.assert_invalid(source, f"outside approved people profile: {name}")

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
        self.assert_invalid(source, "exactly four researcher cards")

    def test_current_member_identity_and_order_are_preserved(self):
        min_card, cheon_card = self.member_cards[-2:]
        swapped = self.source.replace(min_card, "SWAP").replace(cheon_card, min_card).replace("SWAP", cheon_card)
        for source in (swapped,
                       self.source.replace("Seunghyun Cheon", "Other researcher"),
                       self.source.replace("<h3>Chaerim Min</h3>", "<h3>Other researcher</h3>")):
            with self.subTest(source=source[-120:]):
                self.assert_invalid(source, "current member identity or order")

    def test_cheon_is_required_once_in_current_members(self):
        for source in (self.source.replace(self.cheon, ""),
                       self.source.replace(self.cheon, self.cheon * 2),
                       self.source.replace(self.cheon, "").replace("</main>", self.cheon + "</main>"),
                       self.source.replace(self.cheon, "").replace(ALUMNI_NOTICE, self.cheon)):
            with self.subTest(source=source[-120:]):
                self.assert_invalid(source, "exactly four researcher cards")

    def test_cheon_co_supervision_is_required_beside_the_name(self):
        moved = self.cheon.replace(self.co_supervision, "").replace("</h3>", "</h3>" + self.co_supervision)
        for source in (self.source.replace(self.co_supervision, ""),
                       self.source.replace('class="member-supervision"', 'class="other-supervision"'),
                       self.source.replace("Dr. Kiwoong Kim", "Dr. Other Supervisor"),
                       self.source.replace(self.cheon, moved)):
            with self.subTest(source=source[-120:]):
                self.assert_invalid(source, "co-supervision must share the current member heading")

    def test_cheon_and_supervisor_names_are_restricted_to_the_approved_elements(self):
        for name in ("Seunghyun Cheon", "Kiwoong Kim"):
            for marker in ("</main>", ALUMNI_NOTICE, '<div class="advisor-copy">'):
                source = self.source.replace(marker, marker + f"<p>{name}</p>")
                with self.subTest(name=name, marker=marker):
                    self.assert_invalid(source, f"outside approved people profile: {name}")

    def test_people_navigation_keeps_all_four_sections_in_order(self):
        for old, new in (('href="#advisors"', 'href="#pi"'),
                         ('<a href="#alumni">Alumni</a>', "")):
            with self.subTest(old=old):
                self.assert_invalid(self.source.replace(old, new), "page navigation")


if __name__ == "__main__":
    unittest.main()
