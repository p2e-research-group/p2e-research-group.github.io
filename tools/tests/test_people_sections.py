"""Regression coverage for the public member/advisor/alumni boundaries."""
from pathlib import Path
import re
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from validate_public_site import NAMED_COLLABORATORS, validate_people_sections


class PeopleSectionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = (ROOT / "people.html").read_text(encoding="utf-8")
        cls.advisors = re.search(r'<section[^>]*id="advisors"[^>]*>.*?</section>', cls.source, re.S)[0]
        cls.cards = re.findall(r'<article class="advisor-card">.*?</article>', cls.advisors, re.S)
        cls.members = re.search(r'<section[^>]*id="researchers"[^>]*>.*?</section>', cls.source, re.S)[0]
        cls.member_cards = re.findall(r'<article class="researcher-card">.*?</article>', cls.members, re.S)
        cls.co_supervision = '<span class="member-supervision">(co-supervised by Dr. Kiwoong Kim)</span>'
        cls.alumni = re.search(r'<section[^>]*id="alumni"[^>]*>.*?</section>', cls.source, re.S)[0]
        cls.cheon, cls.chaerim = re.findall(r'<article class="alumni-card">.*?</article>', cls.alumni, re.S)

    def assert_invalid(self, source, message):
        self.assertTrue(any(message in error for error in validate_people_sections(source)))

    def test_current_page_has_two_current_members_two_advisors_and_two_alumni(self):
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
            for marker in ("</main>", "<h3>Jisoo Kim</h3>", "<h3>Chaerim Min</h3>"):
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

    def test_only_the_two_approved_profiles_belong_in_alumni(self):
        for source in (self.source.replace(self.alumni, ""),
                       self.source.replace(self.alumni, self.alumni * 2),
                       self.source.replace(self.cheon, ""),
                       self.source.replace(self.chaerim, self.cheon),
                       self.source.replace(self.cheon, self.chaerim),
                       self.source.replace("Chaerim Min", "Other researcher"),
                       self.source.replace(self.chaerim, "").replace("</main>", self.chaerim + "</main>"),
                       self.source.replace("</main>", '<article class="alumni-card"></article></main>'),
                       self.source.replace(self.cheon, self.cheon + "<article>Example person</article>"),
                       self.source.replace(self.cheon, self.cheon + '<p class="alumni-empty">TBD</p>')):
            with self.subTest(source=source[-120:]):
                self.assert_invalid(source, "alumni")

    def test_alumni_affiliations_are_attached_to_the_right_people(self):
        for source in (self.source.replace("Hanwha Ocean", "Other employer"),
                       self.source.replace("Hanwha Ocean, from Jan 2027", "Hanwha Ocean"),
                       self.source.replace(" (RIST), from Jan 2027", ""),
                       self.source.replace("alumni-next", "unclassified")):
            with self.subTest(source=source[-120:]):
                self.assert_invalid(source, "incorrect alumni affiliation")
        stale = self.source.replace(self.cheon, self.cheon.replace("</h3>", "</h3><p>– present</p>"))
        self.assert_invalid(stale, "still marked present")

    def test_current_member_facts_are_not_copied_to_alumni(self):
        for card, label in ((self.cheon, "Period"), (self.chaerim, "Joined")):
            facts = f'<dl class="member-facts"><dt>{label}</dt><dd>Example date</dd></dl>'
            self.assert_invalid(self.source.replace(card, card.replace("</h3>", "</h3>" + facts)),
                                "omit current member facts from alumni")

    def test_current_member_count_is_preserved(self):
        source = self.source.replace('class="researcher-card"', 'class="alumni-card"', 1)
        self.assert_invalid(source, "exactly two researcher cards")

    def test_current_member_identity_and_order_are_preserved(self):
        first, second = self.member_cards
        swapped = self.source.replace(first, "SWAP").replace(second, first).replace("SWAP", second)
        for source in (swapped, self.source.replace("Soo Won Son", "Other researcher"),
                       self.source.replace("Jisoo Kim", "Chaerim Min")):
            with self.subTest(source=source[-120:]):
                self.assert_invalid(source, "current member identity or order")

    def test_alumni_must_not_also_appear_as_current_members(self):
        for name in ("Seunghyun Cheon", "Chaerim Min"):
            duplicate = self.members.replace("</article>", f"<p>{name}</p></article>", 1)
            self.assert_invalid(self.source.replace(self.members, duplicate), name)

    def test_cheon_co_supervision_is_required_beside_the_name(self):
        moved = self.cheon.replace(self.co_supervision, "").replace("</h3>", "</h3>" + self.co_supervision)
        for source in (self.source.replace(self.co_supervision, ""),
                       self.source.replace('class="member-supervision"', 'class="other-supervision"'),
                       self.source.replace("Dr. Kiwoong Kim", "Dr. Other Supervisor"),
                       self.source.replace(self.cheon, moved)):
            with self.subTest(source=source[-120:]):
                self.assert_invalid(source, "co-supervision must share the alumni heading")

    def test_cheon_and_supervisor_names_are_restricted_to_the_approved_elements(self):
        for name in ("Seunghyun Cheon", "Kiwoong Kim"):
            for marker in ("</main>", "<h3>Jisoo Kim</h3>", '<div class="advisor-copy">'):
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
