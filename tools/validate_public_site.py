#!/usr/bin/env python3
"""Validate the static, public-only P2E website."""

from __future__ import annotations

import re
import sys
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit

from compare_shared_records import Document, by_class


ROOT = Path(__file__).resolve().parents[1]
BASE_URL = "https://p2e-research-group.github.io/"
PUBLIC_PAGES = (
    "index.html",
    "research.html",
    "people.html",
    "publications.html",
    "ip.html",
    "join.html",
)
HTML_FILES = PUBLIC_PAGES + ("404.html",)
REQUIRED_ASSETS = (
    "assets/site.css",
    "assets/components.css",
    "assets/responsive.css",
    "assets/editorial-polish.css",
    "assets/site.js",
    "assets/slide.js",
    "assets/lab.css",
    "assets/interiors.css",
    "assets/p2e-favicon-v2.svg",
    "assets/p2e-mark-v2.svg",
    "assets/p2e-lockup-v2.svg",
    "assets/p2e-og-v2.png",
    "assets/han-sol-jung.jpg",
)
PROHIBITED_PATHS = ("group.html", "news.html", "contact.html", "assets/i18n")
PROHIBITED_TEXT = (
    "research ownership",
    "methods & research assets",
    "research assets preserve reusable learning",
    "bop model & interface library",
    "reusable plant-system assets",
    "models do not define plant reality",
    "source of truth",
    "source-of-truth",
    "public case-study standard",
    "manuscript directions",
    "authorship principle",
    "ip principle",
    "ownership ladder",
    "maturity gate",
    "evidence gate",
    "decision gate",
    "formal supervision of",
)
NAMED_COLLABORATORS = (
    "Kiwoong Kim",
    "Dowan Kim",
    "Seungjun Baek",
    "Yongtae Kim",
    "Kyungmin Lee",
    "Sun Choi",
    "Kyoungrok Kim",
    "Seunghyun Cheon",
    "Joongjin Han",
    "Gibaek Lee",
)


class PageParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.links: list[str] = []
        self.assets: list[str] = []
        self.ids: set[str] = set()
        self.canonicals: list[str] = []
        self.og_urls: list[str] = []
        self.og_images: list[str] = []
        self.document_languages: list[str] = []
        self.body_languages: list[str] = []
        self.robots: list[str] = []
        self.language_controls = False
        self.korean_ui = False
        self._in_body = False
        self._non_content = False
        self.nav_links: list[str] = []
        self._in_main_nav = False

    def handle_starttag(self, tag: str, attrs_list: list[tuple[str, str | None]]) -> None:
        attrs = dict(attrs_list)
        element_id = attrs.get("id")
        if element_id:
            self.ids.add(element_id)
        classes = set((attrs.get("class") or "").split())
        if tag == "html":
            self.document_languages.append(attrs.get("lang") or "")
        if tag == "body":
            self._in_body = True
            self.body_languages.append(attrs.get("data-lang") or "")
        if tag in {"script", "style"}:
            self._non_content = True
        if "data-lang-button" in attrs or "lang-toggle" in classes:
            self.language_controls = True
        self.korean_ui |= "lang-ko" in classes or (attrs.get("lang") or "").lower().split("-")[0] == "ko"
        for name in ("aria-label", "title", "alt", "placeholder"):
            self.korean_ui |= bool(re.search(r"[가-힣]", attrs.get(name) or ""))
        if tag == "nav" and attrs.get("id") == "main-menu":
            self._in_main_nav = True
        if tag == "a" and attrs.get("href"):
            href = attrs["href"] or ""
            self.links.append(href)
            if self._in_main_nav:
                self.nav_links.append(href)
        if tag in {"img", "script"} and attrs.get("src"):
            self.assets.append(attrs["src"] or "")
        if tag in {"img", "source"} and attrs.get("srcset"):
            self.assets.extend(s.split()[0] for s in attrs["srcset"].split(",") if s.strip())
        if tag == "link" and attrs.get("href"):
            href = attrs["href"] or ""
            if attrs.get("rel") == "canonical":
                self.canonicals.append(href)
            elif attrs.get("rel") in {"stylesheet", "icon"}:
                self.assets.append(href)
        if tag == "meta":
            if (attrs.get("name") or "").lower() == "robots":
                self.robots.extend((attrs.get("content") or "").lower().replace(",", " ").split())
            prop = attrs.get("property")
            if prop == "og:url" and attrs.get("content"):
                self.og_urls.append(attrs["content"] or "")
            if prop == "og:image" and attrs.get("content"):
                self.og_images.append(attrs["content"] or "")

    def handle_data(self, data: str) -> None:
        if self._in_body and not self._non_content:
            self.korean_ui |= bool(re.search(r"[가-힣]", data))

    def handle_endtag(self, tag: str) -> None:
        if tag == "body":
            self._in_body = False
        if tag in {"script", "style"}:
            self._non_content = False
        if tag == "nav" and self._in_main_nav:
            self._in_main_nav = False


def local_target(current: Path, value: str) -> tuple[Path, str | None] | None:
    if not value or value.startswith(("mailto:", "tel:", "javascript:")):
        return None
    split = urlsplit(value)
    if split.scheme or split.netloc:
        return None
    path = unquote(split.path)
    if not path:
        return current, split.fragment or None
    if path.startswith("/"):
        target = ROOT / path.lstrip("/")
    else:
        target = current.parent / path
    if target.is_dir():
        target /= "index.html"
    return target.resolve(), split.fragment or None


def canonical_for(page: str) -> str:
    return BASE_URL if page == "index.html" else BASE_URL + page


def validate_people_sections(source: str) -> list[str]:
    """Keep current members, the approved advisors and alumni distinct."""
    errors = []
    root = Document(source).root
    sections = {name: [e for e in root.elements()
                       if e.tag == "section" and e.attrs.get("id") == name]
                for name in ("researchers", "advisors", "alumni")}
    for name, matches in sections.items():
        if len(matches) != 1:
            errors.append(f"people.html: expected one {name} section")

    approved_names = set()
    if len(sections["researchers"]) == 1:
        members = sections["researchers"][0]
        cards = by_class(members, "researcher-card")
        articles = [e for e in members.elements() if e.tag == "article"]
        if len(cards) != 2 or cards != articles or cards != by_class(root, "researcher-card"):
            errors.append("people.html: expected exactly two researcher cards in the current members section")
        names = [[e.text().strip() for e in card.elements() if e.tag == "h3"] for card in cards]
        if names != [["Soo Won Son"], ["Jisoo Kim"]]:
            errors.append("people.html: current member identity or order is incorrect")
        if by_class(members, "tags") or by_class(members, "interface-line"):
            errors.append("people.html: researcher tags or mapping blocks remain")

    if len(sections["advisors"]) == 1:
        advisors = sections["advisors"][0]
        headings = [e.text().strip() for e in advisors.elements() if e.tag == "h2"]
        if headings != ["Research & Engineering Advisors"]:
            errors.append("people.html: incorrect advisors heading")
        cards = by_class(advisors, "advisor-card")
        expected = (("Kyoungrok Kim", "Kyoungrok Kim"), ("Dowan Kim", "Dowan Kim, Ph.D."))
        articles = [e for e in advisors.elements() if e.tag == "article"]
        if len(cards) != len(expected) or cards != articles or cards != by_class(root, "advisor-card"):
            errors.append("people.html: expected two advisor cards in the advisors section")
        for card, (name, heading) in zip(cards, expected):
            names = [e.text().strip() for e in card.elements() if e.tag == "h3"]
            roles = [e.text().strip() for e in by_class(card, "advisor-role")]
            if names == [heading] and roles == ["Research & Engineering Advisor"]:
                approved_names.add(name)
            else:
                errors.append("people.html: advisor identity or role is incorrect")

    if len(sections["alumni"]) == 1:
        alumni = sections["alumni"][0]
        cards = by_class(alumni, "alumni-card")
        articles = [e for e in alumni.elements() if e.tag == "article"]
        titles = [e.text().strip() for e in alumni.elements() if e.tag == "h2"]
        if (titles != ["Alumni"] or len(cards) != 2 or cards != articles
                or cards != by_class(root, "alumni-card") or by_class(root, "alumni-empty")):
            errors.append("people.html: expected two alumni cards in the alumni section")
        else:
            cheon, chaerim = cards
            headings = [e for e in cheon.elements() if e.tag == "h3"]
            labels = by_class(headings[0], "member-name") if len(headings) == 1 else []
            supervision = by_class(headings[0], "member-supervision") if len(headings) == 1 else []
            expected_supervision = "(co-supervised by Dr. Kiwoong Kim)"
            if (len(labels) != 1 or labels[0].tag != "span" or labels[0].text().strip() != "Seunghyun Cheon"
                    or len(supervision) != 1 or supervision[0].tag != "span"
                    or supervision[0].text().strip() != expected_supervision
                    or " ".join(headings[0].text().split()) != "Seunghyun Cheon " + expected_supervision):
                errors.append("people.html: Cheon's name and co-supervision must share the alumni heading")
            else:
                approved_names.update(("Seunghyun Cheon", "Kiwoong Kim"))
            if [e.text().strip() for e in chaerim.elements() if e.tag == "h3"] != ["Chaerim Min"]:
                errors.append("people.html: incorrect alumni identity or order")
            destinations = ("Research Institute of Industrial Science & Technology (RIST), from Jan 2027",
                            "Hanwha Ocean, from Jan 2027")
            for card, destination in zip(cards, destinations):
                lines = [" ".join(e.text().split()) for e in by_class(card, "alumni-next")]
                if lines != ["Next affiliation: " + destination]:
                    errors.append("people.html: incorrect alumni affiliation")
            if by_class(alumni, "member-facts") or any(e.tag in ("dt", "dd", "time") for e in alumni.elements()):
                errors.append("people.html: omit current member facts from alumni")
            if "– present" in " ".join(alumni.text().split()):
                errors.append("people.html: a former member is still marked present")

    page_text = " ".join(root.text().split())
    for name in ("Soo Won Son", "Jisoo Kim", "Chaerim Min"):
        if page_text.count(name) != 1:
            errors.append(f"people.html: expected exactly one profile for {name}")
    for name in NAMED_COLLABORATORS:
        if name in approved_names and source.count(name) == 1 and page_text.count(name) == 1:
            continue
        if name in source or name in page_text:
            errors.append(f"people.html: named collaborator outside approved people profile: {name}")

    page_navs = by_class(root, "page-nav")
    links = [e.attrs.get("href") for nav in page_navs for e in nav.elements() if e.tag == "a"]
    advisor_labels = [e.text().strip() for nav in page_navs for e in nav.elements()
                      if e.tag == "a" and e.attrs.get("href") == "#advisors"]
    if advisor_labels != ["Advisors"]:
        errors.append("people.html: incorrect advisors page navigation label")
    if len(page_navs) != 1 or links != ["#pi", "#researchers", "#advisors", "#alumni"]:
        errors.append("people.html: page navigation must link to PI, current members, advisors and alumni")
    return errors


def main() -> int:
    errors: list[str] = []
    parsed: dict[Path, PageParser] = {}

    for rel in PUBLIC_PAGES + REQUIRED_ASSETS + ("robots.txt", "sitemap.xml"):
        if not (ROOT / rel).is_file():
            errors.append(f"missing required file: {rel}")
    for rel in PROHIBITED_PATHS:
        if (ROOT / rel).exists():
            errors.append(f"prohibited path exists: {rel}")

    for rel in HTML_FILES:
        path = ROOT / rel
        if not path.is_file():
            errors.append(f"missing HTML file: {rel}")
            continue
        parser = PageParser()
        parser.feed(path.read_text(encoding="utf-8"))
        parsed[path.resolve()] = parser
        expected = canonical_for(rel)
        if parser.canonicals != [expected]:
            errors.append(f"{rel}: canonical must be {expected!r}")
        if parser.og_urls != [expected]:
            errors.append(f"{rel}: og:url must be {expected!r}")
        expected_image = BASE_URL + "assets/p2e-og-v2.png"
        if parser.og_images != [expected_image]:
            errors.append(f"{rel}: og:image must be {expected_image!r}")
        # data-lang="en" is also the CSS fallback: the complete English site must
        # render when JavaScript/storage is unavailable or old KO preferences exist.
        if parser.document_languages != ["en"] or parser.body_languages != ["en"]:
            errors.append(f"{rel}: English must be the static document and body language")
        if parser.language_controls or parser.korean_ui:
            errors.append(f"{rel}: interactive language controls or Korean UI remain")
        if rel == "404.html" and "noindex" not in parser.robots:
            errors.append(f"{rel}: missing noindex for the error page")
        elif rel in PUBLIC_PAGES and {"noindex", "nofollow", "none"}.intersection(parser.robots):
            errors.append(f"{rel}: public page unexpectedly excluded from search")
        expected_nav = ["index.html", "research.html", "people.html", "publications.html", "ip.html", "join.html"]
        observed_nav = [href.lstrip("/") for href in parser.nav_links]
        if observed_nav != expected_nav:
            errors.append(f"{rel}: primary navigation must contain the six public pages in order")

    for current, parser in list(parsed.items()):
        for value in parser.links + parser.assets:
            if "group.html" in value:
                errors.append(f"{current.name}: removed page linked: {value}")
            target_info = local_target(current, value)
            if target_info is None:
                continue
            target, fragment = target_info
            try:
                target.relative_to(ROOT.resolve())
            except ValueError:
                errors.append(f"{current.name}: local target leaves repository: {value}")
                continue
            if not target.is_file():
                errors.append(f"{current.name}: broken local target: {value}")
                continue
            if fragment and target.suffix.lower() == ".html":
                target_parser = parsed.get(target)
                if target_parser is None:
                    target_parser = PageParser()
                    target_parser.feed(target.read_text(encoding="utf-8"))
                    parsed[target] = target_parser
                if fragment not in target_parser.ids:
                    errors.append(f"{current.name}: missing fragment target: {value}")

    searchable = []
    for path in ROOT.rglob("*"):
        if not path.is_file() or ".git" in path.parts:
            continue
        if path.suffix.lower() not in {".html", ".js", ".json", ".md", ".txt", ".xml", ".yml", ".yaml"}:
            continue
        searchable.append((path, path.read_text(encoding="utf-8").lower()))
    for phrase in PROHIBITED_TEXT:
        for path, text in searchable:
            if phrase.lower() in text:
                errors.append(f"{path.relative_to(ROOT)}: prohibited public/internal phrase: {phrase}")
    errors.extend(validate_people_sections((ROOT / "people.html").read_text(encoding="utf-8")))

    publications = (ROOT / "publications.html").read_text(encoding="utf-8")
    if publications.count('class="publication-item"') != 13:
        errors.append("publications.html: expected 13 publication records")
    ip_page = (ROOT / "ip.html").read_text(encoding="utf-8")
    if len(re.findall(r'<td(?: role="cell")? class="no">', ip_page)) != 23:
        errors.append("ip.html: expected 23 public registry records")
    try:
        from build_ip_portfolio import load_data, render
        if render(ip_page, load_data(ROOT)) != ip_page:
            errors.append('ip.html: generated portfolio differs from verified source data')
    except (ValueError, AssertionError, KeyError, OSError) as exc:
        errors.append(f'IP portfolio validation failed: {exc}')

    try:
        sitemap = ET.parse(ROOT / "sitemap.xml")
        ns = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9"}
        urls = [node.text for node in sitemap.findall("s:url/s:loc", ns)]
        expected_urls = [canonical_for(page) for page in PUBLIC_PAGES]
        if urls != expected_urls:
            errors.append("sitemap.xml: URLs must exactly match the six canonical public pages")
    except (ET.ParseError, OSError) as exc:
        errors.append(f"sitemap.xml: parse failure: {exc}")

    robots = (ROOT / "robots.txt").read_text(encoding="utf-8")
    if "Disallow:" in robots or f"Sitemap: {BASE_URL}sitemap.xml" not in robots:
        errors.append("robots.txt: crawl policy or Sitemap URL is incorrect")

    if errors:
        print("Public-site validation failed:")
        for error in sorted(set(errors)):
            print(f"- {error}")
        return 1
    print("Validated 7 HTML files, 6 canonical pages, public-only content, links, metadata and assets.")
    print("Verified 13 publications, 23 IP records, 2 current researchers, 2 advisors and 2 alumni.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
