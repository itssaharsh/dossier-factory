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

The twelve companies run before this check (24 and 30 Nov) were not corrected: a reference is never changed after its
company's run. Any check of them is recorded below, for information only, and does not change a grade.
