# Every wrong, unknown and contested live field

Twelve real companies, six core fields each, one build per company on the frozen stage 4 (`grade.py` has the rules).
As published: 33 right, 22 wrong, 11 unknown, 6 not graded. With the eight reference values that a
later check against the companies' own pages found different (`SOURCES.md`), it would be 32 right, 25 wrong, 11 unknown, 4 not graded.

Every returned value below carries a citation that satisfies the specification's rule (one sentence that names the
company, has a statement phrase and a value in the field's format). "States it for this company" is whether the
sentence really says that about this company. No miss is budget exhaustion: every build ended under the 80-unit cap.

| Root cause of a wrong field | Cells |
|---|---|
| stale source: the sentence was true earlier or is an old third-party figure | 6 |
| sentence about something else: it fits the specification's rule but states another fact | 6 |
| wrong entity: a subsidiary, another company's officer or a person, not this company | 4 |
| part, not total: one funding round returned where the total was asked | 4 |
| lookalike company: the page is about a different company with a similar name | 1 |
| close call: the company's own page says this; the reference differs | 1 |

| Company | Field | Returned | Reference | Status | Grade | States it for this company | Root cause | Citation | Cited sentence |
|---|---|---|---|---|---|---|---|---|---|
| runway.com | legal name | RUNWAY EXPRESS LLC | Runway AI, Inc. | known | wrong | no | lookalike company | https://truckingdatabase.com/companies/dot/3455379 | RUNWAY EXPRESS LLC is an Interstate DOT registered company based in COLUMBUS OH. |
| runway.com | headquarters | New York | New York City | contested | right | — | — | https://craft.co/runway-ai/locations | Runway Corporate Headquarters, Office Locations and Addresses / Craft.co Runway is headquartered in New York, 201 Moore St, Brooklyn, United |
| runway.com | CEO | Chang She | Cristóbal Valenzuela / Anastasis Germanidis | contested | wrong | no | wrong entity | https://runway.com/news/introducing-runway-fund | LanceDB is building the infrastructure layer that makes that possible, and Runway is one of the few investors who understands why that matte |
| runway.com | founded | 2018 | 2018 | contested | right | — | — | https://baike.baidu.com/en/item/Runway/2474091 | Runway is an artificial intelligence company founded in New York, USA in 2018, co-founded by three New York University graduates including C |
| runway.com | headcount | 201-500 | 579 | contested | wrong | yes | stale source | https://contactout.com/company/Runway-66167 | Runway is a Computer Software company located in San Francisco, CA, US with 280 employees. |
| runway.com | funding | $100M | $860M | contested | wrong | no | sentence about something else | https://runway.com/news/runway-opens-london-hq | Announcing London as Runway's new European headquarters and world model research hub, with a planned $100M investment in the UK AI ecosystem |
| stripe.com | legal name | STRIPE, LLC | Stripe, Inc. | known | wrong | no | wrong entity | https://opencorpdata.com/lei/549300CLHGIPTCYHQ143 | STRIPE, LLC (LEI# 549300CLHGIPTCYHQ143) is a legal entity registered with . |
| stripe.com | headquarters | San Francisco | South San Francisco, California and Dublin, Ireland | contested | wrong | yes | close call | https://stripe.com/en-sk/newsroom/information | Stripe has dual headquarters in San Francisco and Dublin, as well as offices in London, Paris, Singapore, Tokyo, and other locations around  |
| stripe.com | founded | 2010 | 2010 | contested | right | — | — | https://bytebridge.medium.com/stripe-inc-a-comprehensive-report-d6c422b66ce1 | Stripe, Inc. — A Comprehensive Report Founders and History Founders Stripe, Inc. was founded in 2010 by Irish brothers Patrick and John Coll |
| stripe.com | headcount | 1001-5000 | — | known | not graded | — | — | https://www.makerstations.io/stripe-employee-statistics/ | Explore Stripe employee statistics for 2026, including headcount growth, department distribution, office locations, salaries, layoffs, reven |
| stripe.com | funding | — | $9,810M | unknown | unknown | — | no gathered sentence states it in the specification's form (the build ended under its budget) | — | — |
| databricks.com | legal name | — | Databricks, Inc. | unknown | unknown | — | no gathered sentence states it in the specification's form (the build ended under its budget) | — | — |
| databricks.com | founded | 2013 | 2013 | contested | right | — | — | https://www.databricks.com/company/about-us | Databricks was founded in 2013 by the original creators of the lakehouse architecture and open source projects Apache Spark™, Delta Lake, ML |
| databricks.com | headcount | — | 12,000-17,306 | unknown | unknown | — | no gathered sentence states it in the specification's form (the build ended under its budget) | — | — |
| databricks.com | funding | $500M | Approximately $32,000,000,000 | contested | wrong | yes, for one round | part, not total | https://www.databricks.com/company/newsroom/press-releases/databricks-raises-series-i-investment-43b-valuation | Rowe Price, joined by new investors Capital One Ventures, Ontario Teachers' Pension Plan and strategic investor NVIDIA San Francisco, CA — S |
| figma.com | CEO | Dylan Field | Dylan Field | contested | right | — | — | https://www.figma.com/five-years-of-figma/ | Figma co-founder and CEO Dylan Field reflects on the journey and its surprises, and the power of the browser to make design accessible to al |
| figma.com | founded | 2012 | 2012 | contested | right | — | — | https://authorityprompt.com/company/figma | Company overview Legal name: Figma, Inc. Founded: 2012 in San Francisco, California, USA. |
| figma.com | funding | $749M | $1,400M | contested | wrong | yes | stale source | https://tracxn.com/d/companies/figma/__ax4OtPOcmyjsFUT81_oGsjztypgqH8K3cQ0_zcUnNBo | Figma has raised $749M in funding from investors like Greylock Partners, Andreessen Horowitz and Sequoia Capital. |
| notion.so | legal name | — | Notion Labs, Inc. | unknown | unknown | — | no gathered sentence states it in the specification's form (the build ended under its budget) | — | — |
| notion.so | headquarters | San Francisco | San Francisco, CA | contested | right | — | — | https://builtin.com/company/notion/offices | Notion Offices Notion is headquartered in San Francisco and has 6 office locations. |
| notion.so | founded | 2013 | 2013 | contested | right | — | — | http://en.wikipedia.org/wiki/Notion_(productivity_software) | Notion Labs, Inc. was created as a startup in San Francisco, California, founded in 2013 by Ivan Zhao, Akshay Kothari, Chris Prucha, Jessica |
| notion.so | headcount | 11-50 | a range | known | not graded | — | — | http://notion.so/personal | You must be a non-paying Notion customer, with less than **50** employees and **under $10M** in funding from an accredited investor. |
| notion.so | funding | $10M | $344M | contested | wrong | no | sentence about something else | http://notion.so/personal | You must be a non-paying Notion customer, with less than **50** employees and **under $10M** in funding from an accredited investor. |
| vercel.com | legal name | — | Vercel Inc. | unknown | unknown | — | no gathered sentence states it in the specification's form (the build ended under its budget) | — | — |
| vercel.com | headquarters | San Francisco | San Francisco, California | contested | right | — | — | https://aventure.vc/companies/vercel-san-francisco-ca-us/employees | Staff, leadership, and office locations for Vercel headquartered in San Francisco, CA, US. |
| vercel.com | CEO | Guillermo Rauch | Guillermo Rauch | contested | right | — | — | https://vercel.com/blog/vercel-ship-2026-recap | Guillermo Rauch (CEO, Vercel) opened Ship SF with a vision for the next era of software and agentic infrastructure: interfaces generated for |
| vercel.com | founded | 2015 | 2015 | contested | right | — | — | https://corpdigest.com/company/vercel | Vercel was founded in 2015. |
| vercel.com | headcount | 1001-5000 | 966 | contested | wrong | no | sentence about something else | https://vercel.com/blog/vercel-ship-2026-recap | The companies that win the next decade will build on infrastructure designed for agents from the start, and thousands of people gathered acr |
| vercel.com | funding | $9,300M | $863M | contested | wrong | no | sentence about something else | https://vercel.com/blog/series-f | Today, Vercel announced an important milestone: a Series F funding round valuing our company at $9.3 billion. |
| anthropic.com | legal name | — | Anthropic, PBC | unknown | unknown | — | no gathered sentence states it in the specification's form (the build ended under its budget) | — | — |
| anthropic.com | CEO | Dario Amodei | Dario Amodei | contested | right | — | — | https://derrick-app.com/company/anthropic/executives | Anthropic's executive team includes 10 tracked leaders as of 2026-09-29, led by Dario Amodei (Co-Founder and Chief Executive Officer). |
| anthropic.com | headcount | 501-1000 | 5300 | contested | wrong | yes | stale source | https://aifunding.me/insights/anthropic-funding-trajectory | With approximately 1,000 employees, Anthropic has deployed $7M per team member ... |
| anthropic.com | funding | $65,000M | $142,490M | contested | wrong | yes, for one round | part, not total | https://www.anthropic.com/news/series-h | Anthropic has raised $65 billion in Series H funding led by Altimeter Capital, Dragoneer, Greenoaks, and Sequoia Capital. |
| canva.com | legal name | — | Canva, Inc. | unknown | unknown | — | no gathered sentence states it in the specification's form (the build ended under its budget) | — | — |
| canva.com | headquarters | Austin | Sydney | contested | wrong | no | wrong entity | https://craft.co/canva-us/locations | Canva US Headquarters and Office Locations Canva US is headquartered in Austin, 3212 E Cesar Chavez St, Building 1, Suite 1300, United State |
| canva.com | founded | 2013 | 2013 | contested | right | — | — | https://corpdigest.com/company/canva/company-history | Canva was founded in 2013, but the idea started years earlier when Melanie Perkins and Cliff Obrecht built "Fusion Books," a highly successf |
| canva.com | headcount | 1001-5000 | 5800 | known | wrong | no | sentence about something else | https://au.linkedin.com/in/zachkitschke | I'm Canva's Chief Marketing &amp;amp; Communications Officer and one of the company's earliest employees, having joined as its fifth team me |
| canva.com | funding | $248M | $569M | contested | wrong | yes | stale source | https://millionrounds.com/company/canva | Canva has raised $248M across 11 rounds since 2013. |
| airtable.com | legal name | — | Formagrid Inc, dba Airtable | unknown | unknown | — | no gathered sentence states it in the specification's form (the build ended under its budget) | — | — |
| airtable.com | CEO | Howie Liu | — | known | not graded | — | — | https://www.airtable.com/videos/airtable-la-welcome | Watch Airtable CEO and co-founder Howie Liu at Airtable LA as he unveils a new generation of Airtable, built for work in the AI era. |
| airtable.com | founded | 2012 | 2012 | contested | right | — | — | https://corpdigest.com/company/airtable | Airtable was founded in 2012. |
| airtable.com | headcount | 1001-5000 | — | contested | not graded | — | — | https://www.airtable.com/about | About Airtable Where ideas become infrastructure In 2012, we started with a simple belief: the people who know the work should build the sys |
| airtable.com | funding | $3M | $1,400M | contested | wrong | yes, for one round | part, not total | https://en.wikipedia.org/wiki/Airtable | In February 2015, Airtable raised $3 million from Caffeinated Capital, Freestyle Capital, Data Collective, and CrunchFund. |
| plaid.com | legal name | — | Plaid Inc. | unknown | unknown | — | no gathered sentence states it in the specification's form (the build ended under its budget) | — | — |
| plaid.com | CEO | Zach Perret | Zach Perret | contested | right | — | — | https://siliconvalleyinvestclub.com/companies/plaid/team/zach-perret/ | Zach Perret is the co-founder and CEO of Plaid. |
| plaid.com | founded | 2013 | 2013 | contested | right | — | — | https://corpdigest.com/company/plaid/company-history | Companies / Plaid Inc. / History Company History Plaid History: Founding, Growth & Key Milestones Founded 2013 in San Francisco, California, |
| plaid.com | headcount | 201-500 | 1361 | contested | wrong | no | sentence about something else | https://plaid.com/press/ | Plaid works with thousands of companies, including fintechs like Venmo and SoFi, several Fortune 500 companies, and many of the largest bank |
| plaid.com | funding | $575M | $1,300M | contested | wrong | yes, for one round | part, not total | https://plaid.com/blog/our-latest-fundraise/ | We’re happy to share that we’ve raised ~$575M led by Franklin Templeton, alongside Fidelity Management and Research, and others including ex |
| zapier.com | legal name | — | Zapier, Inc. | unknown | unknown | — | no gathered sentence states it in the specification's form (the build ended under its budget) | — | — |
| zapier.com | headquarters | New England | San Francisco, California | contested | wrong | no | wrong entity | https://zapier.com/blog/process-automation | Based in New England, Allisa has been writing about tech and marketing for years—and specifically about AI and automation for Zapier since 2 |
| zapier.com | CEO | Wade Foster | Wade Foster | contested | right | — | — | https://zapier.com/blog/author/wade-foster/ | Wade Foster is a Co-founder and CEO at Zapier. |
| zapier.com | founded | 2011 | 2011 | contested | right | — | — | https://boldrankers.com/zapier-review/ | Zapier is a trusted company founded in 2011, used by over 2 million users and thousands of businesses worldwide. |
| zapier.com | headcount | 1001-5000 | — | known | not graded | — | — | https://leadiq.com/c/zapier/5a1d98b523000052008758b7/employee-directory | Zapier Employee Directory Software Development California, United States 1001-5000 Employees Zapier is a software development company based  |
| zapier.com | funding | $1M | $1M | contested | right | — | — | https://millionrounds.com/company/zapier | Zapier has raised $1.2M across 4 rounds since 2012. |
| brex.com | legal name | — | Brex Inc. | unknown | unknown | — | no gathered sentence states it in the specification's form (the build ended under its budget) | — | — |
| brex.com | headquarters | Salt Lake City | — | contested | not graded | — | — | https://craft.co/brex/locations | Brex Corporate Headquarters, Office Locations and Addresses / Craft.co Brex is headquartered in Salt Lake City, 650 S 500W Suite 300, United |
| brex.com | CEO | Henrique Dubugras | Pedro Franceschi | contested | wrong | yes | stale source | https://craft.co/brex/executives | Brex's Founder and Co-CEO is Henrique Dubugras. |
| brex.com | founded | 2017 | 2017 | contested | right | — | — | https://www.brex.com/authors | Pedro Franceschi founded Brex in 2017 with Henrique Dubugras, and serves as CEO. |
| brex.com | funding | $315M | $1,500M | contested | wrong | yes | stale source | https://www.brex.com/journal/press/series-c-2 | To date, Brex has raised $315 million in equity financing from Y Combinator Continuity, Kleiner Perkins Digital Growth Fund, Ribbit Capital, |
