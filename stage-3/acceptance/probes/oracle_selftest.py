"""Self-test of oracle.py against the examples the specification itself gives.
Run: python3 -I oracle_selftest.py  (exit 0 = all pass)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from oracle import supported_value, sentences, single_sentence, prose_of, amounts  # noqa: E402

D = "acme-robotics.test"
CASES = [
    # Appendix A.2 table
    ("Dana Ruiz has led Acme Robotics as chief executive since 2021.", "ceo", "Dana Ruiz"),
    ("Acme Robotics CEO: Sam Ortiz.", "ceo", "Sam Ortiz"),
    ("Acme Robotics was founded in 2014.", "founded_year", 2014),
    ("Acme Robotics employs about 120 people.", "headcount_range", "51-200"),
    ("Acme Robotics is reportedly in talks to raise $40M.", "funding_total", None),
    ("Acme Robotics opened a sales office in Porto.", "hq_city", None),
    # §4 examples
    ("Acme Robotics has raised $12M.", "funding_total", 12000000),
    ("Acme Robotics has raised 12 million dollars.", "funding_total", 12000000),
    # A.4 amount forms
    ("Acme Robotics raised $12.5 million.", "funding_total", 12500000),
    ("Acme Robotics raised US$12 million.", "funding_total", 12000000),
    ("Acme Robotics raised USD 12 million.", "funding_total", 12000000),
    ("Acme Robotics raised USD12m.", "funding_total", 12000000),
    ("Acme Robotics raised $12,000,000.", "funding_total", 12000000),
    ("Acme Robotics raised 12,000,000 US dollars.", "funding_total", 12000000),
    ("Acme Robotics raised $3mn and nothing else.", "funding_total", 3000000),
    ("Acme Robotics raised $1bn.", "funding_total", 1000000000),
    ("Acme Robotics raised $250k.", "funding_total", 250000),
    ("Acme Robotics raised €12 million.", "funding_total", None),
    ("Acme Robotics raised A$12 million.", "funding_total", None),
    ("Acme Robotics raised $1.2345k.", "funding_total", None),
    ("Acme Robotics raised $12.5.", "funding_total", None),
    ("Acme Robotics raised $5M and $7M.", "funding_total", None),
    # legal_name
    ("Acme Robotics, Inc. is the legal name of the company.", "legal_name", "Acme Robotics, Inc."),
    ("The legal entity is Acme Robotics Holdings GmbH.", "legal_name", "Acme Robotics Holdings GmbH"),
    ("Acme Robotics AS Holding AB is the registered company.", "legal_name", "Acme Robotics AS"),
    ("Acme Robotics Inc is the registered name.", "legal_name", None),
    ("Its registered name is ACME ROBOTICS EUROPE B.V.", "legal_name", "ACME ROBOTICS EUROPE B.V."),
    ("Acme Robotics Pty Ltd is its legal name.", "legal_name", "Acme Robotics Pty Ltd"),
    # hq_city
    ("Acme Robotics is headquartered in Saint-Étienne, France.", "hq_city", "Saint-Étienne"),
    ("Acme Robotics is based in New York City since 2001.", "hq_city", "New York City"),
    ("Acme Robotics is based in Rio de Janeiro.", "hq_city", "Rio"),
    ("Acme Robotics is not based in Oslo.", "hq_city", None),
    ("Acme Robotics notes it is based in Bergen.", "hq_city", "Bergen"),
    ("Acme Robotics is based in Zürich.", "hq_city", "Zürich"),
    # ceo
    ("Acme Robotics CEO Kara Holt opened the plant.", "ceo", "Kara Holt"),
    ("The CEO of Acme Robotics is Anna Lee Marie Kowalski.", "ceo", None),
    ("The CEO of Acme Robotics is Anna Lee Kowalski.", "ceo", "Anna Lee Kowalski"),
    ("The former CEO of Acme Robotics, Tom Reed, left.", "ceo", None),
    ("Jonas Müller is chief executive officer at Acme Robotics.", "ceo", "Jonas Müller"),
    # founded_year
    ("Acme Robotics was founded in 2011 and incorporated in 2012.", "founded_year", None),
    ("Acme Robotics was founded in 1799.", "founded_year", None),
    ("Acme Robotics was founded in 2015 with $2,000 in savings.", "founded_year", 2015),
    ("Acme Robotics (founded 1998) makes kites.", "founded_year", 1998),
    # headcount
    ("Acme Robotics employs 51-200 people.", "headcount_range", "51-200"),
    ("Acme Robotics employs 45-60 people.", "headcount_range", None),
    ("About 1,200 staff work at Acme Robotics.", "headcount_range", "1001-5000"),
    ("Acme Robotics has 12 employees and raised $3M.", "headcount_range", "11-50"),
    ("Acme Robotics has 12 employees and raised $3M.", "funding_total", 3000000),
    ("Acme Robotics has 20000 employees.", "headcount_range", "10001+"),
    ("Acme Robotics has 0 employees.", "headcount_range", None),
    # naming
    ("AcmeRobotics was founded in 2014.", "founded_year", None),
    ("acme-robotics.test was founded in 2014.", "founded_year", 2014),
    # sentence rule
    ("Acme Robotics was founded in 2014. It raised $5M.", "founded_year", None),
    ("The CEO of Acme Robotics is Dr. Ines Park.", "ceo", None),
    # markdown policy (RUL-2/RUL-3)
    ("[Home](https://x.test/) | [Acme Robotics raised $5M](https://x.test/a) · [Jobs](https://x.test/j)",
     "funding_total", None),
    ("Acme Robotics employs about [300 people](https://x.test/team) across Europe.",
     "headcount_range", "201-500"),
    ("[Mara Quinn](https://x.test/team/mara) is the chief executive of Acme Robotics.", "ceo",
     "Mara Quinn"),
    ("Meet the team of Acme Robotics and [our CEO](https://x.test/t) at the fair, said Tom Lark.",
     "ceo", None),
    ("Acme Robotics CEO](https://x.test/t) Tom Lark spoke.", "ceo", None),
]


def main() -> int:
    bad = 0
    for ex, f, want in CASES:
        got = supported_value(ex, f, D)
        if got != want:
            bad += 1
            print(f"FAIL {f}: {ex!r} -> {got!r}, want {want!r}")
    assert sentences("A b. C d!\nE f? \"G.\" H") == ["A b.", "C d!", "E f?", "\"G.\"", "H"], sentences(
        "A b. C d!\nE f? \"G.\" H")
    assert sentences("Acme Robotics, Inc. is here. Next.") == ["Acme Robotics, Inc. is here.", "Next."]
    assert single_sentence("Acme  Robotics\n was founded.")
    assert prose_of("Kind: news\nFacts: {\"ceo\": \"X Y\"}\n\nBody.") == "Body."
    assert prose_of("Body: text is prose? no\nmore") == ""  # header without empty line
    assert prose_of("Hello there.\n\nMore.") == "Hello there.\n\nMore."
    assert amounts("USD12") != []
    print(f"oracle selftest: {len(CASES) - bad}/{len(CASES)} cases pass")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
