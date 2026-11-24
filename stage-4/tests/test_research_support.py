"""Unit tests for dossier.research.support (Appendix A as pure functions)."""
from __future__ import annotations

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dossier.research import support as S  # noqa: E402

D = "acme-robotics.test"


def sv(excerpt, field, domain=D):
    return S.supported_value(excerpt, field, domain)


class SentencesTest(unittest.TestCase):
    def test_basic_split(self):
        self.assertEqual(S.split_sentences("One. Two! Three? Four"), ["One.", "Two!", "Three?", "Four"])

    def test_closers_belong_to_the_sentence(self):
        self.assertEqual(S.split_sentences('He said "go." Then left.'), ['He said "go."', "Then left."])
        self.assertEqual(S.split_sentences("It was (really) true.) Next."), ["It was (really) true.)", "Next."])
        self.assertEqual(S.split_sentences("Quote ”end.” Next"), ["Quote ”end.”", "Next"])

    def test_no_split_without_following_whitespace(self):
        self.assertEqual(S.split_sentences("Visit acme-robotics.test now."), ["Visit acme-robotics.test now."])
        self.assertEqual(S.split_sentences("Version 1.2 is out."), ["Version 1.2 is out."])

    def test_line_breaks_split(self):
        self.assertEqual(S.split_sentences("A line\nAnother line.\r\nThird"), ["A line", "Another line.", "Third"])

    def test_empty_sentences_dropped(self):
        self.assertEqual(S.split_sentences("\n\n  \nHi.\n"), ["Hi."])

    def test_legal_form_suffix_does_not_end_sentence(self):
        self.assertEqual(S.split_sentences("Acme Robotics Inc. is based in Lisbon. It grows."),
                         ["Acme Robotics Inc. is based in Lisbon.", "It grows."])
        for suf in S.DOTTED_SUFFIXES:
            text = f"Acme {suf} is old. Next."
            self.assertEqual(S.split_sentences(text), [f"Acme {suf} is old.", "Next."], suf)

    def test_suffix_must_be_a_whole_word_and_exact_case(self):
        # "Zinc." is not "Inc."; "inc." is not "Inc."
        self.assertEqual(S.split_sentences("We like zinc. Next one."), ["We like zinc.", "Next one."])
        self.assertEqual(S.split_sentences("Acme inc. Next one."), ["Acme inc.", "Next one."])
        self.assertEqual(S.split_sentences("Acme Corp. Next one."), ["Acme Corp. Next one."])

    def test_single_sentence(self):
        self.assertTrue(S.is_single_sentence("Acme Robotics was founded in 2014."))
        self.assertTrue(S.is_single_sentence("Acme Robotics   was\nfounded in 2014."))  # runs of whitespace
        self.assertFalse(S.is_single_sentence("Acme Robotics was founded. In 2014."))
        self.assertFalse(S.is_single_sentence(""))
        self.assertTrue(S.is_single_sentence("Acme Robotics, Inc. was founded in 2014."))


class PageTest(unittest.TestCase):
    def test_header_and_prose(self):
        h, p = S.split_page("Kind: own\nFacts: {\"ceo\": \"X\"}\n\nFirst. Second.\nThird.")
        self.assertEqual(h, ["Kind: own", 'Facts: {"ceo": "X"}'])
        self.assertEqual(p, "First. Second.\nThird.")

    def test_no_header(self):
        h, p = S.split_page("Acme Robotics was founded in 2014.\n\nMore.")
        self.assertEqual(h, [])
        self.assertEqual(p, "Acme Robotics was founded in 2014.\n\nMore.")

    def test_hyphenated_header_names(self):
        h, p = S.split_page("First-Published-By: wire.test\n\nBody.")
        self.assertEqual(h, ["First-Published-By: wire.test"])
        self.assertEqual(p, "Body.")

    def test_header_name_must_be_capitalised(self):
        for first in ("kind: own", "KIND: own", "Kind Of: own", "Kind-of: own", "Kind:own"):
            h, p = S.split_page(first + "\n\nBody.")
            self.assertEqual(h, [], first)

    def test_header_ends_at_first_empty_line_only(self):
        h, p = S.split_page("Kind: own\n\nNote: not a header.\n\nMore.")
        self.assertEqual(h, ["Kind: own"])
        self.assertEqual(p, "Note: not a header.\n\nMore.")

    def test_header_only(self):
        h, p = S.split_page("Kind: own\nRegistrant: x.test")
        self.assertEqual(len(h), 2)
        self.assertEqual(p, "")

    def test_header_dict(self):
        self.assertEqual(S.header_dict(["Kind: own", "Effective: 2026-01-01"]),
                         {"Kind": "own", "Effective": "2026-01-01"})


class MatchingTest(unittest.TestCase):
    def test_company_name(self):
        self.assertEqual(S.company_name("acme-robotics.test"), "Acme Robotics".lower().replace("acme", "acme"))
        self.assertEqual(S.company_name("acme-robotics.test").lower(), "acme robotics")
        self.assertEqual(S.company_name("quillmate.test"), "quillmate")

    def test_whole_word_names(self):
        self.assertTrue(sv("Acme Robotics was founded in 2014.", "founded_year"))
        # name inside a longer word does not count
        self.assertIsNone(sv("SuperAcme Robotics was founded in 2014.", "founded_year"))
        self.assertIsNone(sv("Acme Robotics2 was founded in 2014.", "founded_year"))
        self.assertIsNone(sv("Acme Roboticsx was founded in 2014.", "founded_year"))
        self.assertEqual(sv("ACME ROBOTICS was founded in 2014.", "founded_year"), 2014)  # case-insensitive
        self.assertEqual(sv("acme-robotics.test was founded in 2014.", "founded_year"), 2014)  # the domain names it
        self.assertEqual(sv("Founded in 2014: www.acme-robotics.test.", "founded_year"), 2014)
        self.assertIsNone(sv("Founded in 2014: xacme-robotics.test.", "founded_year"))
        self.assertIsNone(sv("It was founded in 2014.", "founded_year"))  # names nobody

    def test_whole_word_phrases(self):
        self.assertIsNone(sv("Acme Robotics was refounded in 2014.", "founded_year"))
        self.assertIsNone(sv("Acme Robotics has 120 peopleware.", "headcount_range"))
        self.assertEqual(sv("Acme Robotics employs 120 people.", "headcount_range"), "51-200")
        self.assertEqual(sv("Acme Robotics EMPLOYS 120 PEOPLE.", "headcount_range"), "51-200")

    def test_negating_phrases_whole_word(self):
        for neg in S.NEGATING:
            self.assertIsNone(sv(f"Acme Robotics {neg} be founded in 2014.", "founded_year"), neg)
        # whole word only: "nothing" and "knotted" contain "not" but are other words
        self.assertEqual(sv("Acme Robotics nothing knotted was founded in 2014.", "founded_year"), 2014)
        self.assertEqual(sv("Acme Robotics was founded in 2014 in Notting Hill.", "founded_year"), 2014)
        self.assertEqual(sv("Acme Robotics was founded in 2014, formerly... ok.".replace("formerly... ok", "again"),
                            "founded_year"), 2014)

    def test_spec_examples(self):
        self.assertEqual(sv("Dana Ruiz has led Acme Robotics as chief executive since 2021.", "ceo"), "Dana Ruiz")
        self.assertEqual(sv("Acme Robotics CEO: Sam Ortiz.", "ceo"), "Sam Ortiz")
        self.assertEqual(sv("Acme Robotics was founded in 2014.", "founded_year"), 2014)
        self.assertEqual(sv("Acme Robotics employs about 120 people.", "headcount_range"), "51-200")
        self.assertIsNone(sv("Acme Robotics is reportedly in talks to raise $40M.", "funding_total"))
        self.assertIsNone(sv("Acme Robotics opened a sales office in Porto.", "hq_city"))
        self.assertEqual(sv("Acme Robotics has raised $12M.", "funding_total"), 12000000)
        self.assertEqual(sv("Acme Robotics has raised 12 million dollars.", "funding_total"), 12000000)

    def test_not_a_single_sentence(self):
        self.assertIsNone(sv("Acme Robotics is great. It was founded in 2014.", "founded_year"))
        self.assertEqual(sv("Acme Robotics, Inc. was founded in 2014.", "founded_year"), 2014)


class LegalNameTest(unittest.TestCase):
    def test_suffix_forms(self):
        self.assertEqual(sv("The legal name is Acme Robotics, Inc.", "legal_name"), "Acme Robotics, Inc.")
        self.assertEqual(sv("The registered name is Acme Robotics Inc. today.", "legal_name"), "Acme Robotics Inc.")
        self.assertEqual(sv("Registered as Acme Robotics GmbH here.", "legal_name"), "Acme Robotics GmbH")
        self.assertEqual(sv("Registered as Acme Robotics A/S here.", "legal_name"), "Acme Robotics A/S")
        self.assertEqual(sv("Registered as Acme Robotics, s.r.o. here.", "legal_name"), "Acme Robotics, s.r.o.")
        self.assertEqual(sv("The legal entity is Acme Robotics Pty Ltd.", "legal_name"), "Acme Robotics Pty Ltd")

    def test_every_suffix(self):
        for suf in S.SUFFIXES:
            self.assertEqual(sv(f"The legal name is Acme Robotics {suf} here", "legal_name"),
                             f"Acme Robotics {suf}", suf)

    def test_extra_words_between(self):
        self.assertEqual(sv("The legal name is Acme Robotics Holdings Ltd today.", "legal_name"),
                         "Acme Robotics Holdings Ltd")
        self.assertEqual(sv("The legal name is Acme Robotics UK Ltd today.", "legal_name"), "Acme Robotics UK Ltd")

    def test_no_suffix_no_value(self):
        self.assertIsNone(sv("The legal name is Acme Robotics.", "legal_name"))
        self.assertIsNone(sv("The legal name is Acme Robotics Group.", "legal_name"))

    def test_suffix_exact_case_and_boundary(self):
        self.assertIsNone(sv("The legal name is Acme Robotics INC.", "legal_name"))
        self.assertIsNone(sv("The legal name is Acme Robotics Ltdx.", "legal_name"))
        self.assertIsNone(sv("The legal name is Acme Robotics ASA2", "legal_name"))
        self.assertEqual(sv("The legal name is Acme Robotics ASA", "legal_name"), "Acme Robotics ASA")  # ASA, not AS
        self.assertEqual(sv("The legal name is Acme Robotics AS", "legal_name"), "Acme Robotics AS")

    def test_shortest_wins(self):
        # Several texts start at the same place: the shortest counts.
        self.assertEqual(sv("The legal name is Acme Robotics Ltd Inc. here", "legal_name"), "Acme Robotics Ltd")

    def test_domain_as_name(self):
        self.assertEqual(sv("Legal name: acme-robotics.test Ltd", "legal_name"), "acme-robotics.test Ltd")

    def test_conflicting_values(self):
        self.assertIsNone(sv("Registered as Acme Robotics Ltd and also Acme Robotics Inc. elsewhere", "legal_name"))
        self.assertEqual(sv("Registered as Acme Robotics Ltd, Acme Robotics Ltd again", "legal_name"),
                         "Acme Robotics Ltd")

    def test_bare_name_is_not_a_value_when_a_suffixed_one_exists(self):
        self.assertEqual(
            sv("The register records Acme Robotics AS as the registered name of the firm trading as Acme Robotics.",
               "legal_name"), "Acme Robotics AS")

    def test_needs_statement_phrase(self):
        self.assertIsNone(sv("Acme Robotics Ltd sells arms.", "legal_name"))


class HqCityTest(unittest.TestCase):
    def test_simple(self):
        self.assertEqual(sv("Acme Robotics is headquartered in Lisbon.", "hq_city"), "Lisbon")
        self.assertEqual(sv("Acme Robotics is based in Lisbon, Portugal.", "hq_city"), "Lisbon")
        self.assertEqual(sv("Acme Robotics has its head office in Aix-Marseille Provence.", "hq_city"),
                         "Aix-Marseille Provence")  # joined by "-" and by a single space
        self.assertEqual(sv("Based in Valencia, Acme Robotics serves the region.", "hq_city"), "Valencia")

    def test_longest_run(self):
        self.assertEqual(sv("Acme Robotics is based in New York.", "hq_city"), "New York")
        self.assertEqual(sv("Acme Robotics is based in Winston-Salem Forsyth.", "hq_city"), "Winston-Salem Forsyth")
        self.assertEqual(sv("Acme Robotics has headquarters in Zürich.", "hq_city"), "Zürich")
        self.assertEqual(sv("Acme Robotics has its registered seat in Sao Paulo.", "hq_city"), "Sao Paulo")

    def test_needs_a_capitalised_word_right_after(self):
        self.assertIsNone(sv("Acme Robotics is based in the city of Lisbon.", "hq_city"))
        self.assertIsNone(sv("Acme Robotics is based in lisbon.", "hq_city"))
        self.assertIsNone(sv("Acme Robotics is based in  Lisbon.".replace("  ", "  "), "hq_city") or None)
        self.assertIsNone(sv("Acme Robotics is based in NYC.", "hq_city"))  # uppercase word is not capitalised
        self.assertIsNone(sv("Acme Robotics is based in LISBON.", "hq_city"))

    def test_two_places_conflict(self):
        self.assertIsNone(sv("Acme Robotics is based in Lisbon and headquartered in Porto.", "hq_city"))
        self.assertEqual(sv("Acme Robotics is based in Lisbon and headquartered in Lisbon.", "hq_city"), "Lisbon")

    def test_run_not_part_of_longer_run(self):
        self.assertIsNone(sv("Acme Robotics Headquartered In Lisbon.", "hq_city"))

    def test_negation(self):
        self.assertIsNone(sv("Acme Robotics is not based in Lisbon.", "hq_city"))
        self.assertIsNone(sv("Acme Robotics plans to be based in Lisbon.", "hq_city"))


class CeoTest(unittest.TestCase):
    def test_two_and_three_words(self):
        self.assertEqual(sv("Acme Robotics CEO Dana Ruiz joined.", "ceo"), "Dana Ruiz")
        self.assertEqual(sv("Acme Robotics CEO Dana Marie Ruiz joined.", "ceo"), "Dana Marie Ruiz")
        self.assertIsNone(sv("Acme Robotics CEO Dana Marie Anne Ruiz joined.", "ceo"))  # four words: no name
        self.assertIsNone(sv("Acme Robotics CEO Dana joined.", "ceo"))

    def test_removals_separate_words(self):
        self.assertEqual(sv("Dana Ruiz is chief executive officer of Acme Robotics.", "ceo"), "Dana Ruiz")
        self.assertEqual(sv("Acme Robotics Dana Ruiz chief executive Sam Ortiz.", "ceo") or "x", "x")  # two names
        self.assertEqual(sv("As CEO of Acme Robotics, Priya Dalton sets the direction.", "ceo"), "Priya Dalton")
        self.assertEqual(sv("Acme Robotics chief executive Leila Moreau oversees six.", "ceo"), "Leila Moreau")

    def test_unicode_names(self):
        self.assertEqual(sv("Acme Robotics CEO is Jürgen Müller.", "ceo"), "Jürgen Müller")

    def test_two_people_conflict(self):
        self.assertIsNone(sv("Acme Robotics CEO Dana Ruiz succeeded Sam Ortiz.", "ceo"))

    def test_same_name_twice_is_fine(self):
        self.assertEqual(sv("Dana Ruiz, the CEO of Acme Robotics, thanked Dana Ruiz.", "ceo"), "Dana Ruiz")

    def test_uppercase_and_inner_capitals_are_not_name_words(self):
        self.assertIsNone(sv("Acme Robotics CEO DANA RUIZ joined.", "ceo"))
        self.assertIsNone(sv("Acme Robotics CEO McDonald joined.", "ceo"))

    def test_former_and_would_negate(self):
        self.assertIsNone(sv("Dana Ruiz is the former chief executive of Acme Robotics.", "ceo"))
        self.assertIsNone(sv("Dana Ruiz will become chief executive of Acme Robotics.", "ceo"))
        self.assertIsNone(sv("Dana Ruiz is not the chief executive of Acme Robotics.", "ceo"))

    def test_other_officers_do_not_count(self):
        self.assertIsNone(sv("Dmitri Fenwick is the chief technology officer of acme-robotics.test.", "ceo"))


class NumbersTest(unittest.TestCase):
    def nums(self, s):
        return [t for _, _, t in S.numbers(s)]

    def test_numbers(self):
        self.assertEqual(self.nums("120 and 1,200 and 12.5 and 12,000,000"), ["120", "1,200", "12.5", "12,000,000"])

    def test_not_numbers(self):
        self.assertEqual(self.nums("A2014 2014th 1,23 1,2345 1.2.3 12,34,567"), [])
        self.assertEqual(self.nums("v3 3x x3"), [])

    def test_trailing_punctuation(self):
        self.assertEqual(self.nums("In 2014, 120."), ["2014", "120"])

    def test_range_holds_two_numbers(self):
        self.assertEqual(self.nums("51-200 employees"), ["51", "200"])


class FoundedTest(unittest.TestCase):
    def test_years(self):
        self.assertEqual(sv("Acme Robotics was founded in 1800.", "founded_year"), 1800)
        self.assertEqual(sv("Acme Robotics was founded in 2099.", "founded_year"), 2099)
        self.assertIsNone(sv("Acme Robotics was founded in 1799.", "founded_year"))
        self.assertIsNone(sv("Acme Robotics was founded in 2100.", "founded_year"))
        self.assertIsNone(sv("Acme Robotics was founded in 214.", "founded_year"))
        self.assertIsNone(sv("Acme Robotics was founded in 20140.", "founded_year"))

    def test_second_year_conflicts(self):
        self.assertIsNone(sv("Acme Robotics was founded in 2014 and moved in 2019.", "founded_year"))
        self.assertEqual(sv("Acme Robotics was founded in 2014, and again 2014.", "founded_year"), 2014)

    def test_amount_is_not_a_year(self):
        self.assertIsNone(sv("Acme Robotics raised $2014 when it was founded.", "founded_year"))
        self.assertEqual(sv("Acme Robotics raised $12M when founded in 2014.", "founded_year"), 2014)

    def test_number_next_to_letter_is_not_a_number(self):
        self.assertIsNone(sv("Acme Robotics was founded in 2014th.", "founded_year"))
        self.assertIsNone(sv("Acme Robotics was founded in c2014.", "founded_year"))

    def test_phrases(self):
        for p in ("founded", "founding", "established", "incorporated"):
            self.assertEqual(sv(f"Acme Robotics {p} 2014.", "founded_year"), 2014, p)


class HeadcountTest(unittest.TestCase):
    def test_ranges(self):
        cases = {1: "1-10", 10: "1-10", 11: "11-50", 50: "11-50", 51: "51-200", 200: "51-200", 201: "201-500",
                 500: "201-500", 501: "501-1000", 1000: "501-1000", 1001: "1001-5000", 5000: "1001-5000",
                 5001: "5001-10000", 10000: "5001-10000", 10001: "10001+", 250000: "10001+"}
        for n, r in cases.items():
            self.assertEqual(sv(f"Acme Robotics employs {n} people.", "headcount_range"), r, n)

    def test_zero_is_not_a_value(self):
        self.assertIsNone(sv("Acme Robotics employs 0 people.", "headcount_range"))

    def test_comma_numbers_and_words(self):
        self.assertEqual(sv("Acme Robotics employs roughly 1,200 people.", "headcount_range"), "1001-5000")
        self.assertEqual(sv("Estimated staff at Acme Robotics: 3,148 employees.", "headcount_range"), "1001-5000")

    def test_stated_range(self):
        self.assertEqual(sv("Acme Robotics has 51-200 employees.", "headcount_range"), "51-200")
        self.assertEqual(sv("Acme Robotics has 60-100 employees.", "headcount_range"), "51-200")
        self.assertIsNone(sv("Acme Robotics has 100-300 employees.", "headcount_range"))  # spans two ranges
        self.assertEqual(sv("Acme Robotics has 11-50 employees.", "headcount_range"), "11-50")

    def test_decimal_is_not_a_value(self):
        self.assertIsNone(sv("Acme Robotics employs 12.5 people.", "headcount_range"))

    def test_other_numbers_conflict(self):
        self.assertIsNone(sv("Acme Robotics employs 120 people across 3 offices.", "headcount_range"))
        self.assertIsNone(sv("Since 2014 Acme Robotics employs 120 people.", "headcount_range"))

    def test_amount_digits_do_not_count(self):
        self.assertEqual(sv("Acme Robotics employs 120 people and raised $12M.", "headcount_range"), "51-200")
        self.assertEqual(sv("Acme Robotics employs 120 people and raised 12 million dollars.", "headcount_range"),
                         "51-200")

    def test_range_of(self):
        self.assertIsNone(S.range_of(0))
        self.assertEqual(S.range_of(7), "1-10")


class FundingTest(unittest.TestCase):
    def v(self, amount):
        return sv(f"Acme Robotics has raised {amount} so far.", "funding_total")

    def test_symbol_forms(self):
        self.assertEqual(self.v("$12M"), 12000000)
        self.assertEqual(self.v("$12m"), 12000000)
        self.assertEqual(self.v("$12 M"), 12)  # " M" is not a scale: the amount is $12
        self.assertEqual(self.v("$12.5 million"), 12500000)
        self.assertEqual(self.v("US$12 million"), 12000000)
        self.assertEqual(self.v("USD 12 million"), 12000000)
        self.assertEqual(self.v("usd12 million"), 12000000)
        self.assertEqual(self.v("$12,000,000"), 12000000)
        self.assertEqual(self.v("$12k"), 12000)
        self.assertEqual(self.v("$12 thousand"), 12000)
        self.assertEqual(self.v("$12mn"), 12000000)
        self.assertEqual(self.v("$1.2bn"), 1200000000)
        self.assertEqual(self.v("$2 billion"), 2000000000)
        self.assertEqual(self.v("$900"), 900)

    def test_dollars_forms(self):
        self.assertEqual(self.v("12 million dollars"), 12000000)
        self.assertEqual(self.v("12,000,000 US dollars"), 12000000)
        self.assertEqual(self.v("12 million US dollars"), 12000000)
        self.assertEqual(self.v("1.5 billion dollars"), 1500000000)
        self.assertEqual(self.v("4,000 dollars"), 4000)

    def test_not_amounts(self):
        for bad in ("12 million euros", "€12M", "£12M", "C$12M", "A$12M", "12M", "$12Million",
                    "12 million", "$1,2000", "$"):
            self.assertIsNone(self.v(bad), bad)

    def test_fractional_dollars_are_not_a_value(self):
        self.assertIsNone(self.v("$12.5"))
        self.assertEqual(self.v("$0.5 million"), 500000)
        self.assertEqual(self.v("$0.0000001 billion".replace("0.0000001", "0.5")), 500000000)

    def test_trailing_letters_or_digits(self):
        self.assertIsNone(self.v("$12Mx"))
        self.assertIsNone(self.v("$12M2"))
        self.assertEqual(sv("Acme Robotics has raised $12M.", "funding_total"), 12000000)
        self.assertEqual(sv("Acme Robotics (funding: $12M) is private.", "funding_total"), 12000000)

    def test_two_amounts(self):
        self.assertIsNone(sv("Acme Robotics raised $12M of $40M.", "funding_total"))
        self.assertEqual(sv("Acme Robotics raised $12M, or 12 million dollars.", "funding_total"), 12000000)

    def test_negations(self):
        self.assertIsNone(sv("Acme Robotics is seeking $12M of funding.", "funding_total"))
        self.assertIsNone(sv("Acme Robotics could raise $12M.", "funding_total"))

    def test_phrases(self):
        for p in ("raised", "funding", "invested", "investment"):
            self.assertEqual(sv(f"Acme Robotics {p} $12M.", "funding_total"), 12000000, p)
        self.assertIsNone(sv("Acme Robotics sold $12M.", "funding_total"))


class WhitespaceTest(unittest.TestCase):
    def test_runs_of_whitespace_in_excerpt(self):
        self.assertEqual(sv("Acme  Robotics   was\nfounded in\t2014.", "founded_year"), 2014)

    def test_normalise(self):
        self.assertEqual(S.normalise_ws("  a \n b\t\tc  "), "a b c")


class MarkdownTest(unittest.TestCase):
    def test_plain_link_in_sentence_counts(self):
        self.assertEqual(sv("Acme Robotics is led by [Dana Ruiz](https://x.test/d), chief executive.", "ceo"),
                         "Dana Ruiz")
        self.assertEqual(sv("Acme Robotics was [founded](https://acme-robotics.test/h) in 2014.", "founded_year"), 2014)

    def test_link_target_contributes_nothing(self):
        self.assertIsNone(sv("See [more](https://acme-robotics.test/founded-2014) here.", "founded_year"))

    def test_nav_bar_states_nothing(self):
        self.assertIsNone(sv("[Home](/) | [Acme Robotics](/) | [Founded 2014](/y)", "founded_year"))
        self.assertIsNone(sv("[About Acme Robotics](/x) · [Founded 2014](/y)", "founded_year"))
        # a single link is not a nav bar
        self.assertEqual(sv("[Acme Robotics](/x) was founded in 2014.", "founded_year"), 2014)

    def test_ceo_phrase_inside_link_text_does_not_count(self):
        self.assertIsNone(sv("Acme Robotics [chief executive](/ceo) is Dana Ruiz.", "ceo"))
        self.assertIsNone(sv("[CEO Dana Ruiz](/team) of Acme Robotics.", "ceo"))
        self.assertEqual(sv("Acme Robotics chief executive is [Dana Ruiz](/team).", "ceo"), "Dana Ruiz")

    def test_ceo_phrase_in_cut_off_links(self):
        self.assertIsNone(sv("Acme Robotics Dana Ruiz [chief executive", "ceo"))
        self.assertIsNone(sv("chief executive](/ceo) Acme Robotics Dana Ruiz", "ceo"))

    def test_text_without_links_unchanged(self):
        self.assertEqual(sv("Acme Robotics CEO Dana Ruiz joined.", "ceo"), "Dana Ruiz")

    def test_markdown_view_spans(self):
        text, spans = S.markdown_view("A [chief executive](/x) is here")
        self.assertEqual(text, "A chief executive is here")
        self.assertEqual(spans, [(2, 17)])


if __name__ == "__main__":
    unittest.main()
