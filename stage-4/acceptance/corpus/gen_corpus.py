import json, os, sys

OUT = sys.argv[1]
os.makedirs(OUT, exist_ok=True)


def page(url, text, epochs=(0, 1), searchable=True, kind="own", facts=None, title=None, static=None):
    reg = url.split("/")[2]
    extra = {"static_text": static} if static else {}
    return {**extra, "url": url, "kind": kind, "epochs": list(epochs), "searchable": searchable,
            "published_at": None, "true_from": None, "title": title or reg,
            "text": text, "facts": facts or {},
            "lineage": {"canonical": None, "first_published_by": None, "registrant": reg}}


def company(domain, pages, research=None):
    name = domain.split(".")[0].replace("-", " ").title()
    d = {"domain": domain, "names": [name], "pages": pages,
         "research": {"nimble": research or {}}}
    with open(os.path.join(OUT, domain + ".json"), "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=1)


company("probe-alpha.test", [
    page("https://probe-alpha.test/about",
         "Probe Alpha makes delivery kites for coastal towns.\nProbe Alpha was founded in 2011.\n"
         "Probe Alpha is headquartered in Saint-Étienne, France.\nProbe Alpha employs 51-200 people.",
         facts={"ceo": "Max Power"}, title="About Probe Alpha"),
    page("https://probe-alpha.test/legal",
         "Probe Alpha Holdings, Inc. is the registered name of Probe Alpha. Probe Alpha has raised $12.5M to date.\n"
         "Probe Alpha might raise $90M next year.\nThe former CEO of Probe Alpha, Tom Reed, left the company.",
         title="Probe Alpha legal"),
    page("https://probe-alpha.test/team", "Probe Alpha CEO: Lena Marsh.\nOur team of Probe Alpha engineers builds every kite by hand.",
         epochs=(0,), title="Probe Alpha team"),
    page("https://probe-alpha.test/team", "Probe Alpha CEO: Rhea Stone.\nOur team of Probe Alpha engineers builds every kite by hand.",
         epochs=(1,), title="Probe Alpha team"),
    page("https://probe-alpha.test/numbers", "Probe Alpha has raised $99M in total.",
         static="Probe Alpha figures: loading.", title="Probe Alpha numbers"),
])

beta_news = ("Probe Beta might name Paul Grant as CEO.\n"
             "Probe Beta Ltd is a trading name used by Probe Beta.")
company("probe-beta.test", [
    page("https://probe-beta.test/",
         "Probe Beta was founded in 2011 and incorporated in 2012.\nProbe Beta employs 45-60 people.\n"
         "Probe Beta raised €20 million from local banks.\nProbe Beta is not headquartered in Oslo.\n"
         "The CEO of Probe Beta is Anna Lee Marie Kowalski.\n"
         "Probe Beta raised $1.2345k in its first crowdfunding round.",
         facts={"ceo": "Probe Beta CEO: Dana Ruiz."}, title="Probe Beta"),
    page("https://probe-beta.test/history",
         "In 1799 a guild of kite makers founded Probe Beta in a barn.\n"
         "Probe Beta registered as a company with the city later.", title="Probe Beta history"),
    page("https://probe-beta.test/news", beta_news, searchable=False, kind="news", title="Probe Beta news"),
], research={e: [
    {"field": "ceo", "value": "Paul Grant", "url": "https://probe-beta.test/news",
     "excerpt": "Probe Beta might name Paul Grant as CEO."},
    {"field": "legal_name", "value": "Probe Beta Ltd", "url": "https://probe-beta.test/news",
     "excerpt": "Probe Beta Ltd is a trading name used by Probe Beta."}] for e in ("0", "1")})

company("probe-gamma.test", [
    page("https://probe-gamma.test/",
         "Probe Gamma notes that it is based in Bergen.\nProbe Gamma (founded 1998) makes kites.\n"
         "About 1,200 staff work at Probe Gamma.\nProbe Gamma has raised 3 million US dollars.\n"
         "Probe Gamma's chief executive officer is Dr. Ines Park.\n"
         "Probe Gamma Ltd is the legal entity behind the brand.", title="Probe Gamma"),
])

company("probe-delta.test", [
    page("https://probe-delta.test/",
         "[Home](https://probe-delta.test/) | [Probe Delta raised $5M](https://probe-delta.test/funding) · "
         "[Jobs](https://probe-delta.test/jobs)\n"
         "Probe Delta CEO Kara Holt opened the new plant.\nProbe Delta is headquartered in Lyon.\n"
         "Probe Delta employs about [300 people](https://probe-delta.test/team) across Europe.\n"
         "Probe Delta was founded in 2003.", title="Probe Delta"),
    page("https://probe-delta.test/offices", "Probe Delta is headquartered in Nantes.", title="Probe Delta offices"),
])

def cut_text():
    """Prose whose first 300 characters (a lite snippet) end inside '400': the cut
    sentence 'Probe Epsilon employs 40' would claim 11-50; the page says 201-500."""
    head = "Probe Epsilon employs 40"
    lines = ["Probe Epsilon tests kites every week."] * 6
    pre = "\n".join(lines) + "\n"
    n = 300 - len(pre) - len(head) - len("Probe Epsilon likes .\n")
    pre += "Probe Epsilon likes " + "a" * n + ".\n"
    assert len(pre) + len(head) == 300, len(pre) + len(head)
    return pre + "Probe Epsilon employs 400 people across two sites.\nThe workshop closes at noon."


company("probe-epsilon.test", [
    page("https://probe-epsilon.test/team",
         "[Mara Quinn](https://probe-epsilon.test/team/mara) is the chief executive of Probe Epsilon.\n"
         "Meet [Probe Epsilon CEO Tom Lark](https://probe-epsilon.test/team/tom) at the fair.",
         title="Probe Epsilon team"),
    page("https://probe-epsilon.test/", "Probe Epsilon was founded in 2016.", title="Probe Epsilon"),
    page("https://probe-epsilon.test/workshop", cut_text(), title="Probe Epsilon workshop"),
])

company("probe-zeta.test", [
    page("https://probe-zeta.test/",
         "Probe Zeta AS Holding AB is the registered company of the group.\n"
         "Probe Zeta was founded in 2015 with $2,000 in savings.\n"
         "Probe Zeta has 12 employees and raised $3M.\n"
         "Probe Zeta has its head office in New York City since 2001.\n"
         "Probe Zeta named Ola Berg as CEO in 2019.\n"
         "ProbeZeta CEO Ivan Drago keeps a blog.", title="Probe Zeta"),
])

company("probe-eta.test", [
    page("https://probe-eta.test/", "Probe Eta builds kites for schools.\nProbe Eta is based in Tromsø.",
         title="Probe Eta"),
    page("https://registry-probe.test/eta",
         "Nils Dahl is chief executive of Probe Eta.\nProbe Eta was founded in 1987.\n"
         "Probe Eta might have been founded in 2001.\nProbe Eta has raised $8M.",
         searchable=False, kind="filing", title="Registry entry"),
], research={e: [
    {"field": "ceo", "value": "Nils Dahl", "url": "https://registry-probe.test/eta",
     "excerpt": "Nils Dahl is chief executive of Probe Eta."},
    {"field": "founded_year", "value": 2001, "url": "https://registry-probe.test/eta",
     "excerpt": "Probe Eta might have been founded in 2001."},
    {"field": "funding_total", "value": 9000000, "url": "https://registry-probe.test/eta",
     "excerpt": "Probe Eta has raised $8M."}] for e in ("0", "1")})


# ---------------------------------------------------------------- stage 2: kind / published / ranking
def page2(url, text, kind, published, title=None):
    p = page(url, text, kind=kind, title=title)
    p["kind"] = kind
    p["published_at"] = published
    return p


company("probe-theta.test", [
    page2("https://probe-theta.test/about", "Probe Theta is headquartered in Oslo.", "own", None),
    page2("https://registry-theta.test/entry", "Probe Theta is headquartered in Bergen.", "filing",
          "2025-01-01T00:00:00Z"),
    page2("https://news-theta.test/c", "Probe Theta is headquartered in Trondheim.\nProbe Theta employs 300 people.",
          "news", "2026-02-01T00:00:00Z"),
    page2("https://news-theta.test/Z-story", "Probe Theta CEO: Ada Lind.", "news", "2026-01-01T00:00:00Z"),
    page2("https://news-theta.test/a-story", "Probe Theta CEO: Bo Lind.", "news", "2026-01-01T01:00:00+01:00"),
    page2("https://probe-theta.test/funding", "Probe Theta has raised $900k.\nProbe Theta has raised $1M in total.",
          "own", None),
    page2("https://agg-theta.test/one", "Probe Theta was founded in 2001.", "aggregator", "2026-02-20"),
    page2("https://agg-theta.test/two", "Probe Theta was founded in 2002.", "aggregator", "2025-01-01T00:00:00Z"),
    page2("https://agg-theta.test/three", "Probe Theta employs 30 people.", "aggregator", "2026-03-01T00:00:00Z"),
    page2("https://www.probe-theta.test/legal", "Probe Theta Oy is the legal name of the company.", None, None),
    page2("https://blog.probe-theta.test/post", "Probe Theta AB is the legal entity, says the blog.", None,
          "2026-03-01T00:00:00Z"),
    page2("https://probe-theta.test.evil.test/x", "Probe Theta Ltd is the registered company.", "Own", None),
])


# ---------------------------------------------------------------- stage 3: history, true_from, versions
def page3(url, text, epochs, effective=None, published=None, kind="own", title=None):
    p = page(url, text, epochs=epochs, kind=kind, title=title)
    p["true_from"] = effective
    p["published_at"] = published
    return p


I = "https://probe-iota.test"
company("probe-iota.test", [
    # legal_name: AS (2018-01-01) -> ASA same date = correction at epoch 1
    page3(I + "/legal", "Probe Iota AS is the legal name of the company.", (0,), "2018-01-01"),
    page3(I + "/legal", "Probe Iota ASA is the legal name of the company.", (1, 2, 3), "2018-01-01"),
    # hq_city: Oslo 2020 -> Bergen 2026-02-01 (change) -> same -> Stavanger 2019-06-01 (correction)
    page3(I + "/about", "Probe Iota is headquartered in Oslo.", (0,), "2020-01-01"),
    page3(I + "/about", "Probe Iota is headquartered in Bergen.", (1, 2), "2026-02-01"),
    page3(I + "/about", "Probe Iota is headquartered in Stavanger.", (3,), "2019-06-01"),
    # ceo: published crossing UTC midnight -> 2025-12-31; same value new Effective (nothing);
    # gone at epoch 2 (change to null); back at epoch 3 (change)
    page3(I + "/ceo", "Probe Iota CEO: Ana Berg.", (0,), None, "2026-01-01T01:00:00+02:00"),
    page3(I + "/ceo", "Probe Iota CEO: Ana Berg.", (1,), "2025-11-01"),
    page3(I + "/ceo", "Probe Iota CEO: Ana Berg.", (3,), "2025-11-01"),
    # founded_year: invalid Effective falls back to Published
    page3(I + "/history", "Probe Iota was founded in 2001.", (0, 1, 2, 3), "2026-02-30", "2025-03-03T10:00:00Z"),
    # funding: none, then $5M (change after initial-unknown), then $4M with no dates (change, null)
    page3(I + "/funding", "Probe Iota has raised $5M.", (1,), "2026-01-15"),
    page3(I + "/funding", "Probe Iota has raised $4M.", (2, 3), None, None),
    # executives
    page3(I + "/team", "Probe Iota CFO: Ina Holm.", (0,), "2024-01-01"),
    page3(I + "/team", "Probe Iota CFO: Ina Holm.\nProbe Iota CTO: Ola Lie.", (1,), "2024-01-01"),
    page3(I + "/team", "Probe Iota CFO: Ina Dahl.\nProbe Iota CTO: Ola Lie.", (2,), "2023-06-01"),
    page3(I + "/team", "Probe Iota CFO: Ina Holm.\nProbe Iota CTO: Ola Lie.", (3,), "2022-01-01"),
    page3(I + "/ops", "Probe Iota COO: Siv Rud.", (3,), "2026-03-01"),
])

K = "https://probe-kappa.test"
company("probe-kappa.test", [
    page3(K + "/hq", "Probe Kappa is headquartered in Oslo.", (0,), "2020-01-01"),
    page3(K + "/hq", "Probe Kappa is headquartered in Bergen.", (1,), "2024-01-01"),
    page3(K + "/hq", "Probe Kappa is headquartered in Trondheim.", (2,), "2022-01-01"),
    page3(K + "/hq", "Probe Kappa moved its archive to a new building.", (3,), "2023-01-01"),
    page3(K + "/hq", "Probe Kappa is headquartered in Lyon.", (4,), None, None),
    page3(K + "/team", "Probe Kappa CEO: Rolf Aas.", (0, 1, 2, 3, 4), "2019-01-01"),
])


# ---------------------------------------------------------------- stage 4: lineage, origins, investors
def page4(url, text, kind="news", epochs=(0, 1, 2, 3), registrant=None, canonical=None, fpb=None,
          searchable=True, published=None, effective=None):
    p = page(url, text, epochs=epochs, kind=kind, searchable=searchable)
    p["lineage"] = {"canonical": canonical, "first_published_by": fpb,
                    "registrant": registrant or url.split("/")[2]}
    p["published_at"] = published
    p["true_from"] = effective
    return p


L = "https://probe-lambda.test"
company("probe-lambda.test", [
    page4(L + "/about", "Probe Lambda is headquartered in Oslo.\n"
          "Probe Lambda raised $10M in a round led by Granite Peak.\nProbe Lambda is led by Dana Ruiz.",
          kind="own", effective="2024-05-02"),
    # lookalike: states own, registered to someone else -> aggregator, origin = company domain
    page4("https://getprobe-lambda.test/about", "Probe Lambda is headquartered in Lyon.", kind="own",
          registrant="shadyhost.test"),
    # syndication: one origin (wire-lambda.test) behind three URLs; a filing adds a second origin
    page4("https://wire-lambda.test/story", "Probe Lambda employs 120 people.", published="2026-01-10T00:00:00Z"),
    page4("https://copyone.test/story", "Probe Lambda employs 120 people.", fpb="WIRE-LAMBDA.TEST.",
          published="2026-01-11T00:00:00Z"),
    page4("https://copytwo.test/s", "Probe Lambda employs 120 people.", canonical="https://wire-lambda.test/story",
          published="2026-01-12T00:00:00Z"),
    page4("https://registry-lambda.test/x", "Probe Lambda employs 150 people.", kind="filing",
          published="2025-06-01T00:00:00Z"),
    # investors: Northwind via two origins (member); Bluebird via one origin twice (not a member)
    page4("https://agg-lambda.test/a", "Northwind Ventures is an investor in Probe Lambda.", kind="aggregator",
          effective="2025-02-01"),
    page4("https://news-lambda.test/b", "Probe Lambda is backed by Northwind Ventures.", effective="2025-01-01"),
    page4("https://agg-lambda.test/c", "Bluebird Capital participated in Probe Lambda's seed round.",
          kind="aggregator"),
    page4("https://mirror-lambda.test/c", "Bluebird Capital participated in Probe Lambda's seed round.",
          kind="aggregator", fpb="agg-lambda.test"),
])

M = "https://probe-mu.test"
_arch = "An archived page."
company("probe-mu.test", [
    page4(M + "/", "Probe Mu builds kites.", kind="own"),
    # chain A: three hops -> origin of the third original (its registrant)
    page4("https://a-mu.test/p", "Probe Mu was founded in 2001.", canonical="https://h1-mu.test/x",
          published="2026-01-01T00:00:00Z"),
    page4("https://h1-mu.test/x", _arch, canonical="https://h2-mu.test/x", searchable=False),
    page4("https://h2-mu.test/x", _arch, canonical="https://h3-mu.test/x", searchable=False),
    page4("https://h3-mu.test/x", _arch, registrant="h3reg.test", searchable=False),
    # chain B: a fourth hop is not followed -> host of the fourth URL
    page4("https://b-mu.test/p", "Probe Mu was founded in 2002.", canonical="https://k1-mu.test/x",
          published="2026-01-02T00:00:00Z"),
    page4("https://k1-mu.test/x", _arch, canonical="https://k2-mu.test/x", searchable=False),
    page4("https://k2-mu.test/x", _arch, canonical="https://k3-mu.test/x", searchable=False),
    page4("https://k3-mu.test/x", _arch, canonical="https://k4-mu.test/x", searchable=False),
    page4("https://k4-mu.test/x", _arch, registrant="k4reg.test", searchable=False),
    # dangling canonical -> host of that URL
    page4("https://c-mu.test/p", "Probe Mu was founded in 2003.", canonical="https://gone-mu.test/missing",
          published="2026-01-03T00:00:00Z"),
    # canonical = own URL -> registrant
    page4("https://d-mu.test/p", "Probe Mu was founded in 2004.", canonical="https://d-mu.test/p",
          registrant="dreg.test", published="2026-01-04T00:00:00Z"),
    # First-Published-By beats Canonical
    page4("https://e-mu.test/p", "Probe Mu was founded in 2005.", canonical="https://h1-mu.test/x",
          fpb="Fpb-Mu.TEST.", published="2026-01-05T00:00:00Z"),
])

N = "https://probe-nu.test"
company("probe-nu.test", [
    page4(N + "/team", "Probe Nu CEO: Kai Moe.\nProbe Nu CFO: Ina Lund.\nProbe Nu CTO: Per Lund.", kind="own",
          epochs=(0, 1, 2)),
    page4(N + "/team", "Probe Nu CEO: Liv Moe.\nProbe Nu CFO: Ina Lund.\nProbe Nu CTO: Per Lund.", kind="own",
          epochs=(3,)),
    page4("https://press-nu.test/a", "Probe Nu CFO: Ina Lund.", epochs=(0, 1, 2, 3), published="2026-01-01T00:00:00Z"),
    page4("https://press-nu.test/b", "Probe Nu CEO: Kai Moe.\nProbe Nu CTO: Per Lund.", epochs=(1,),
          published="2026-01-02T00:00:00Z"),
    page4("https://press-nu.test/c", "Probe Nu CEO: Liv Moe.", epochs=(3,), published="2026-01-03T00:00:00Z"),
])

X = "https://probe-xi.test"
company("probe-xi.test", [
    page4(X + "/investors", "Alpha Ventures is an investor in Probe Xi.", kind="own", epochs=(0, 1), effective="2024-01-01"),
    page4(X + "/backers", "Beta Capital is an investor in Probe Xi.", kind="own", epochs=(1, 2), effective="2023-01-01"),
    page4(X + "/about", "Probe Xi is headquartered in Oslo.", kind="own", epochs=(0, 1, 2), effective="2020-01-01"),
])
