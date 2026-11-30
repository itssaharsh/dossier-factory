# Reference check against primary sources

Each reference (`reference-<domain>.txt`) is one web-search answer from Gemini 2.5 Flash, saved as returned.
On 30 Nov every reference field of the five held-out companies was checked against a page fetched directly from
the company's own site (legal pages for the legal name, the about, careers and funding pages for the rest).
The quotes below were read in the fetched page; the two marked "as returned by the fetch tool" were not re-read in raw HTML.

- **CONFIRMED**: the page states the reference's value (a difference of form only, such as a comma, is noted).
- **CORRECTED**: the page states a different value. The corrected value is in `corrections.json`, which `grade.py`
  applies over the reference. Every correction here was committed before any live run on that company.
- **UNVERIFIED**: no primary page states the field. The cell is still graded against the reference, and `grade.py`
  also prints the totals for checked cells only.

A headcount written as "800+" is taken as 800, the way the specification reads a stated number.

| Company | Field | Reference | Checked value | Status | Source | What the page says |
|---|---|---|---|---|---|---|
| linear.app | legal_name | Linear | Linear Orbit, Inc. | CORRECTED | https://linear.app/terms | SERVICE (AS DEFINED BELOW) PROVIDED BY LINEAR ORBIT, INC. |
| linear.app | hq_city | San Francisco | San Francisco | CONFIRMED | https://linear.app/privacy | 2261 Market St STE 10632 San Francisco, CA 94114 (a mailing address; the company describes itself as fully remote) |
| linear.app | ceo | Karri Saarinen | Karri Saarinen | CONFIRMED | https://linear.app/about | Karri Saarinen Co-founder, CEO |
| linear.app | founded_year | 2019 | 2019 | CONFIRMED | https://linear.app/about | Founded in 2019, Linear has become the tool of choice for more than 50,000 companies |
| linear.app | employees_estimate | 100-141 | — | UNVERIFIED | https://linear.app/about | no headcount on the company's own pages |
| linear.app | total_funding_usd | 134200000 | — | UNVERIFIED | https://linear.app/now/building-our-way | the Series C post states $82M for that round and no total to date |
| ramp.com | legal_name | Ramp Business Corporation | Ramp Business Corporation | CONFIRMED | https://ramp.com/careers | Ramp Business Corporation 28 West 23rd Street, Floor 2 New York, NY 10010 (page footer) |
| ramp.com | hq_city | New York City | New York | CONFIRMED | https://ramp.com/careers | Ramp Business Corporation 28 West 23rd Street, Floor 2 New York, NY 10010 |
| ramp.com | ceo | Eric Glyman / Karim Atiyeh | Eric Glyman / Karim Atiyeh | CONFIRMED | https://ramp.com/blog/ramp-at-60-billion | both authors signed as Co-Founder & Co-CEO, Ramp (as returned by the fetch tool; not re-read in raw HTML) |
| ramp.com | founded_year | 2019 | — | UNVERIFIED | https://ramp.com/blog/ramp-at-60-billion | "Seven years ago" in an October 2026 post implies 2019; the year is not stated |
| ramp.com | employees_estimate | 8474 | — | UNVERIFIED | https://ramp.com/careers | no headcount on the company's own pages |
| ramp.com | total_funding_usd | 5000000000 | — | UNVERIFIED | https://ramp.com/press | no total raised on the company's own pages; the press page gives valuations |
| deel.com | legal_name | Deel, Inc. | — | UNVERIFIED | https://www.deel.com/legal/platform-terms-of-service/ | no legal entity name found on the terms or privacy page |
| deel.com | hq_city | San Francisco, CA | — | UNVERIFIED | https://www.deel.com/about/ | no headquarters stated |
| deel.com | ceo | Alex Bouaziz | Alex Bouaziz | CONFIRMED | https://www.deel.com/about/ | Alex Bouaziz is the CEO and co-founder of Deel |
| deel.com | founded_year | 2019 | 2019 | CONFIRMED | https://www.deel.com/about/ | Founded in 2019, Deel's technology helps companies simplify every aspect of managing an international workforce |
| deel.com | employees_estimate | 12386 | — | UNVERIFIED | https://www.deel.com/about/ | the page says "4,000+ team members" but looks out of date; not used as a correction |
| deel.com | total_funding_usd | 1300000000 | — | UNVERIFIED | https://www.deel.com/about/ | the page says "raised $650 million" and elsewhere "over $600 million"; looks out of date; not used as a correction |
| supabase.com | legal_name | Supabase Inc. | Supabase, Inc. | CONFIRMED | https://supabase.com/terms | Supabase, Inc., having its registered address at 3500 S. DuPont Highway, Dover, Kent County, DE |
| supabase.com | hq_city | San Francisco, CA | — | UNVERIFIED | https://supabase.com/careers | the company says it has no offices; the only address on its pages is a registered agent's in Dover, DE |
| supabase.com | ceo | Paul Copplestone | Paul Copplestone | CONFIRMED | https://supabase.com/blog/series-e | Paul Copplestone, CEO and Co-Founder (as returned by the fetch tool; not re-read in raw HTML) |
| supabase.com | founded_year | 2020 | — | UNVERIFIED | https://supabase.com/about | no founding year on the company's own pages |
| supabase.com | employees_estimate | 512 | 350 | CORRECTED | https://supabase.com/careers | 350+ team members in 60+ countries |
| supabase.com | total_funding_usd | 1100000000 | 1000000000 | CORRECTED | https://supabase.com/about | We've raised $1 billion in funding, backed by some of the world's leading investors. |
| webflow.com | legal_name | Webflow, Inc. | Webflow, Inc. | CONFIRMED | https://webflow.com/legal/dpa | Data importer: Name: Webflow, Inc., provider of the Platform. |
| webflow.com | hq_city | San Francisco, CA | San Francisco | CONFIRMED | https://webflow.com/legal/dpa | Contact Details: 398 11th St., Floor 2, San Francisco, CA 94103 |
| webflow.com | ceo | Linda Tong | Linda Tong | CONFIRMED | https://webflow.com/about | Webflow CEO Linda Tong on Optimizing for AI Search Future (press item on the company's about page) |
| webflow.com | founded_year | 2013 | 2013 | CONFIRMED | https://webflow.com/about | 2013 Year founded |
| webflow.com | employees_estimate | none | 800 | CORRECTED | https://webflow.com/careers | 800+ employees |
| webflow.com | total_funding_usd | 335000000 | 335000000 | CONFIRMED | https://webflow.com/about | $335M Funding to date |

## The twelve earlier companies (information only)

These were run on 24 and 30 Nov, before this check, so nothing here changes a reference or a grade: a reference is never
changed after its company's run. **DIFFERS** means the company's own page states a different value from the reference.
Of 72 fields: 28 confirmed, 8 differ, 36 with no primary page (canva.com refused automated fetching, so all six of its
fields are unverified).

Had the 8 differing values been applied to the twelve, the count would be 32 right, 25 wrong, 11 unknown, 4 not graded instead of 33 right, 22 wrong, 11 unknown, 6 not graded. They were not applied.

| Company | Field | Reference | Value on the page | Status | Source | What the page says |
|---|---|---|---|---|---|---|
| runway.com | legal_name | Runway AI, Inc. | Runway AI, Inc. | CONFIRMED | https://runway.com/privacy-policy | This Privacy Policy describes how Runway AI, Inc. ("Runway," "we", "us" or "our") processes information about you |
| runway.com | hq_city | New York City | — | UNVERIFIED | https://runway.com/careers | "We have offices in New York, San Francisco, Seattle, London, Paris, Tel Aviv and Tokyo."; no headquarters stated |
| runway.com | ceo | Cristóbal Valenzuela / Anastasis Germanidis | — | UNVERIFIED | https://runway.com/news/runway-series-e-funding | "Anastasis Germanidis, co-founder and co-CEO of Runway"; no page read gives Valenzuela's title |
| runway.com | founded_year | 2018 | 2018 | CONFIRMED | https://runway.com/ | "foundingDate":"2018" (structured data in the homepage source) |
| runway.com | employees_estimate | 579 | — | UNVERIFIED | https://runway.com/careers | no headcount on the pages read |
| runway.com | total_funding_usd | 859500000 | — | UNVERIFIED | https://runway.com/news/runway-series-e-funding | "$315 million in Series E funding"; no total to date |
| stripe.com | legal_name | Stripe, Inc. | Stripe, Inc. | CONFIRMED | https://stripe.com/legal/atlas | "our parent company, Stripe, Inc."; the US contracting entity in the services agreement is Stripe, LLC |
| stripe.com | hq_city | South San Francisco, California and Dublin, Ireland | — | UNVERIFIED | https://stripe.com/jobs/search | "South San Francisco HQ" on a job listing; Dublin not stated |
| stripe.com | ceo | Patrick Collison | — | UNVERIFIED | https://stripe.com/about | the page is rendered in the browser; no text returned |
| stripe.com | founded_year | 2010 | — | UNVERIFIED | https://stripe.com/about | the page is rendered in the browser; no text returned |
| stripe.com | employees_estimate | none | — | UNVERIFIED | https://stripe.com/jobs/search | no headcount on the pages read |
| stripe.com | total_funding_usd | 9810000000 | — | UNVERIFIED | https://stripe.com/newsroom | no funding total on the pages read |
| databricks.com | legal_name | Databricks, Inc. | Databricks, Inc. | CONFIRMED | https://www.databricks.com/legal/terms-of-use | between Databricks, Inc. ("Databricks") and our subscribers |
| databricks.com | hq_city | San Francisco, California | San Francisco | CONFIRMED | https://www.databricks.com/company/careers | Headquartered in San Francisco, California, we now have over 30 offices in 20+ countries. |
| databricks.com | ceo | Ali Ghodsi | — | UNVERIFIED | https://www.databricks.com/company/leadership | the page is rendered in the browser; no text returned |
| databricks.com | founded_year | 2013 | 2013 | CONFIRMED | https://www.databricks.com/company/about-us | Databricks was founded in 2013 by the original creators of the lakehouse architecture |
| databricks.com | employees_estimate | 12,000-17,306 | 10000 | DIFFERS | https://www.databricks.com/company/careers | With 10,000+ employees worldwide and an ambitious growth strategy |
| databricks.com | total_funding_usd | Approximately $32,000,000,000 | — | UNVERIFIED | https://www.databricks.com/company/newsroom/press-releases | no funding total on the pages read |
| figma.com | legal_name | Figma, Inc. | Figma, Inc. | CONFIRMED | https://www.figma.com/tos/ | These Terms of Service are entered into between you ("Customer") and Figma, Inc. |
| figma.com | hq_city | San Francisco | San Francisco | CONFIRMED | https://www.figma.com/privacy/ | Figma, Inc. 760 Market St, Floor 10 San Francisco, CA 94102 |
| figma.com | ceo | Dylan Field | Dylan Field | CONFIRMED | https://www.figma.com/newsroom/ | Dylan Field CEO & Co-founder |
| figma.com | founded_year | 2012 | 2012 | CONFIRMED | https://www.figma.com/newsroom/ | Founded in 2012, Figma's full-stack creative canvas brings teams, agents, code, and design together |
| figma.com | employees_estimate | 2877 | 1800 | DIFFERS | https://www.figma.com/newsroom/ | Information is as of or for the three months ended December 31, 2025. Figma has over 1,800 employees globally |
| figma.com | total_funding_usd | 1400000000 | — | UNVERIFIED | https://www.figma.com/newsroom/ | no total raised stated on the pages read |
| notion.so | legal_name | Notion Labs, Inc. | Notion Labs, Inc. | CONFIRMED | https://www.notion.com/about | © 2026 Notion Labs, Inc. (copyright footer; the legal pages could not be read) |
| notion.so | hq_city | San Francisco, CA | San Francisco | CONFIRMED | https://www.notion.com/about | Notion is based in beautiful downtown San Francisco, with offices around the world. |
| notion.so | ceo | Ivan Zhao | Ivan Zhao | CONFIRMED | https://www.notion.com/careers | Ivan Zhao CEO & Founder, Notion |
| notion.so | founded_year | 2013 | — | UNVERIFIED | https://www.notion.com/about | no founding year on the page read |
| notion.so | employees_estimate | 1777 to 3976 | — | UNVERIFIED | https://www.notion.com/careers | no headcount on the page read |
| notion.so | total_funding_usd | 344000000 | — | UNVERIFIED | https://www.notion.com/blog | no funding total on the pages read |
| vercel.com | legal_name | Vercel Inc. | Vercel Inc. | CONFIRMED | https://vercel.com/legal/terms | Vercel Inc. ("Vercel", "we", "us" and/or "our") provides access to Vercel's Services. |
| vercel.com | hq_city | San Francisco, California | — | UNVERIFIED | https://vercel.com/legal/privacy-policy | the only address on the pages read is a mailing address in Covina, CA |
| vercel.com | ceo | Guillermo Rauch | Guillermo Rauch | CONFIRMED | https://vercel.com/blog/series-f | Guillermo Rauch CEO and Founder, Vercel |
| vercel.com | founded_year | 2015 | 2015 | CONFIRMED | https://vercel.com/blog/series-f | Our founding insight back in 2015 was simple |
| vercel.com | employees_estimate | 966 | — | UNVERIFIED | https://vercel.com/careers | no headcount on the pages read |
| vercel.com | total_funding_usd | 863000000 | — | UNVERIFIED | https://vercel.com/blog/series-f | the Series F post states "The $300M investment" for that round and no total to date |
| anthropic.com | legal_name | Anthropic, PBC | Anthropic, PBC | CONFIRMED | https://www.anthropic.com/legal/consumer-terms | These Terms are a contract between you and Anthropic, PBC |
| anthropic.com | hq_city | San Francisco, California, U.S. | San Francisco | CONFIRMED | https://www.anthropic.com/legal/privacy | Anthropic PBC with a registered address at 548 Market St, PMB 90375, San Francisco, CA 94104 (a registered address) |
| anthropic.com | ceo | Dario Amodei | — | UNVERIFIED | https://www.anthropic.com/company | no CEO title on the pages read |
| anthropic.com | founded_year | 2021 | — | UNVERIFIED | https://www.anthropic.com/company | no founding year on the pages read |
| anthropic.com | employees_estimate | 5300 | — | UNVERIFIED | https://www.anthropic.com/careers | no headcount on the pages read |
| anthropic.com | total_funding_usd | 142490000000 | — | UNVERIFIED | https://www.anthropic.com/news/series-h | "Anthropic has raised $65 billion in Series H funding"; no total to date stated |
| canva.com | legal_name | Canva, Inc. | — | UNVERIFIED | https://www.canva.com/policies/terms-of-use/ | the site refused automated fetching (HTTP 403); not checked |
| canva.com | hq_city | Sydney | — | UNVERIFIED | https://www.canva.com/about/ | not checked (HTTP 403) |
| canva.com | ceo | Melanie Perkins | — | UNVERIFIED | https://www.canva.com/about/ | not checked (HTTP 403) |
| canva.com | founded_year | 2013 | — | UNVERIFIED | https://www.canva.com/about/ | not checked (HTTP 403) |
| canva.com | employees_estimate | 5800 | — | UNVERIFIED | https://www.canva.com/about/ | not checked (HTTP 403) |
| canva.com | total_funding_usd | 569000000 | — | UNVERIFIED | https://www.canva.com/newsroom/news/ | not checked (HTTP 403) |
| airtable.com | legal_name | Formagrid Inc, dba Airtable | Formagrid Inc, dba Airtable | CONFIRMED | https://www.airtable.com/tos | These Terms of Service ... of Formagrid Inc, dba Airtable |
| airtable.com | hq_city | San Francisco, CA | San Francisco | CONFIRMED | https://www.airtable.com/about | San Francisco HQ 1 Front Street, Floor 28 San Francisco, CA 94111 |
| airtable.com | ceo | none | — | UNVERIFIED | https://www.airtable.com/newsroom/airtable-joins-bending-spoons | no Airtable CEO named on the pages read |
| airtable.com | founded_year | 2012 | 2012 | CONFIRMED | https://www.airtable.com/about | In 2012, we started with a simple belief |
| airtable.com | employees_estimate | none | 700 | DIFFERS | https://www.airtable.com/about | Where we work 700 people, 5 offices, one shared system |
| airtable.com | total_funding_usd | 1400000000 | 1360000000 | DIFFERS | https://www.airtable.com/newsroom | $1.36B total funding to date |
| plaid.com | legal_name | Plaid Inc. | Plaid Inc. | CONFIRMED | https://plaid.com/legal/ | This Policy applies to Plaid Inc., Plaid Financial Ltd., and Plaid, B.V. |
| plaid.com | hq_city | San Francisco, California | San Francisco | CONFIRMED | https://plaid.com/careers/ | San Francisco HQ London Office New York City Office |
| plaid.com | ceo | Zach Perret | — | UNVERIFIED | https://plaid.com/blog/our-latest-fundraise/ | the post is signed by Zach Perret; no page read states his title |
| plaid.com | founded_year | 2013 | — | UNVERIFIED | https://plaid.com/blog/series-b/ | "When we started building Plaid in 2012"; no founding statement |
| plaid.com | employees_estimate | 1361 | 900 | DIFFERS | https://plaid.com/company/ | 900+ team members have joined our mission (the page may be out of date) |
| plaid.com | total_funding_usd | 1300000000 | — | UNVERIFIED | https://plaid.com/blog/our-latest-fundraise/ | "we've raised ~$575M led by Franklin Templeton" is one round; no total to date |
| zapier.com | legal_name | Zapier, Inc. | Zapier, Inc. | CONFIRMED | https://zapier.com/terms | Zapier, Inc. is a Delaware corporation |
| zapier.com | hq_city | San Francisco, California | San Francisco | CONFIRMED | https://zapier.com/terms | Zapier, Inc. 548 Market St. #62411 San Francisco, CA 94104-5401 (a mailing address; the company is fully remote) |
| zapier.com | ceo | Wade Foster | Wade Foster | CONFIRMED | https://zapier.com/blog/author/wade-foster/ | Wade Foster is a Co-founder and CEO at Zapier. |
| zapier.com | founded_year | 2011 | 2012 | DIFFERS | https://zapier.com/press | "Zapier was founded in 2012 by Wade Foster, Mike Knoop, and Bryan Helmig."; the same site's /about markup says foundingDate 2011 |
| zapier.com | employees_estimate | none | 800 | DIFFERS | https://zapier.com/press | We're 800+ people across 40 countries |
| zapier.com | total_funding_usd | 1300000 | 1300000 | CONFIRMED | https://zapier.com/press | Zapier raised $1.3 million in 2012. |
| brex.com | legal_name | Brex Inc. | Brex LLC | DIFFERS | https://www.brex.com/legal/privacy | refers to Brex, LLC, a wholly owned subsidiary of Capital One, N.A., and its affiliates |
| brex.com | hq_city | none | — | UNVERIFIED | https://www.brex.com/about | no headquarters stated; the footer lists San Francisco and Salt Lake City addresses |
| brex.com | ceo | Pedro Franceschi | Pedro Franceschi | CONFIRMED | https://www.brex.com/journal | CEO Pedro Franceschi shares what this means for Brex |
| brex.com | founded_year | 2017 | — | UNVERIFIED | https://www.brex.com/about | no founding year on the pages read |
| brex.com | employees_estimate | 1418 | — | UNVERIFIED | https://www.brex.com/careers | no headcount on the pages read |
| brex.com | total_funding_usd | 1500000000 | — | UNVERIFIED | https://www.brex.com/journal | no funding total on the pages read |
