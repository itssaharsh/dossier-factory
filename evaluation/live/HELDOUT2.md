# Second held-out set: six companies, references from primary sources only

Chosen on 30 Nov 2026 before any result on them existed: posthog.com, sentry.io, gitlab.com, mercury.com,
elevenlabs.io, retool.com. The first held-out five (`FACTORY.md` §10) were read during the root-cause work, so they
no longer count as held out.

How each reference was made: one reader per company fetched only the company's own pages, registry or filing pages
and its own press releases, and recorded for each field the value, the page and the sentence that states it. No
encyclopedia, directory, data vendor or news article was used. A field with no primary source is left empty and is
not graded: 26 of the 36 cells have a value. The quoted sentences are as returned by the page-fetching tool,
which may shorten a page; each URL is given so the sentence can be checked.

The rule: these files are committed before run 7 is dispatched and before any live build on these companies. One
live build per company for each service compared, no retries, nothing edited; `grade.py` grades them with the
rules in its docstring.

| Company | Field | Reference | Source date | Source |
|---|---|---|---|---|
| posthog.com | legal_name | PostHog Inc. |  | https://posthog.com/privacy : "which are offered by PostHog Inc. (formerly known as Hiberly Inc.) and/or any of its subsidiaries and/or affiliates" |
| posthog.com | hq_city | not graded | | No headquarters: the company's pages describe a remote team and say only 'headquartered in the United States'. Two co-CEOs: either name is right. |
| posthog.com | ceo | James Hawkins / Tim Glaser |  | https://posthog.com/about : "James Hawkins ... Co-CEO ... Tim Glaser ... Co-CEO (team cards)" |
| posthog.com | founded_year | 2020 |  | https://posthog.com/handbook/company/story : "PostHog was founded by James and Tim on January 23, 2020." |
| posthog.com | employees_estimate | 200 | early 2026 entry | https://posthog.com/handbook/company/story : "~200 people and a product list too long to keep reciting!" |
| posthog.com | total_funding_usd | 194000000 | October 2025 entry | https://posthog.com/handbook/company/story : "Total raised since 2020 is ~$194m, and we're ~140 people now." |
| sentry.io | legal_name | Functional Software, Inc. |  | https://sentry.io/legal/terms/ : "These Sentry Terms of Service ("Agreement") are entered into by and between Functional Software, Inc. d/b/a Sentry" |
| sentry.io | hq_city | San Francisco |  | https://sentry.io/legal/privacy/ : "Our address is Functional Software, Inc., 45 Fremont Street, 8th Floor, San Francisco, CA 94105." |
| sentry.io | ceo | Milin Desai | 2026-04-28 | https://sentry.io/about/press-releases/sentry-launches-seer-agent/ : "Milin Desai, CEO, Sentry" |
| sentry.io | founded_year | 2008 | 2018-05-23 | https://sentry.io/about/press-releases/sentry-announces-16m-series-b-round-with-nea-and-accel/ : "Co-founded in 2008 by David Cramer and Chris Jennings" |
| sentry.io | employees_estimate | not graded | | No primary page states a headcount. The funding total is the latest one the company itself states (May 2022). |
| sentry.io | total_funding_usd | 217000000 | 2022-05-04 | https://sentry.io/about/press-releases/sentry-raises-90-million-in-series-e-funding-to-expand-and-drive-adoption-of-developer-first-application-monitoring/ : "bringing the company's total funding to $217 million" |
| gitlab.com | legal_name | GitLab Inc. | 2026-04-23 | https://about.gitlab.com/privacy/ : "United States: GitLab Inc., 268 Bush Street no. 350, San Francisco, CA 94104" |
| gitlab.com | hq_city | not graded | | No headquarters: the company says it is all-remote. Founding year left out: its own page gives 2011 for the project and 2014 for the company. No primary page with a funding total could be fetched. |
| gitlab.com | ceo | Bill Staples |  | https://about.gitlab.com/company/team/e-group/ : "Bill Staples - Chief Executive Officer" |
| gitlab.com | founded_year | not graded | | No headquarters: the company says it is all-remote. Founding year left out: its own page gives 2011 for the project and 2014 for the company. No primary page with a funding total could be fetched. |
| gitlab.com | employees_estimate | 2500 | 2026-06 | https://about.gitlab.com/company/ : "Team members 2,500+" |
| gitlab.com | total_funding_usd | not graded | | No headquarters: the company says it is all-remote. Founding year left out: its own page gives 2011 for the project and 2014 for the company. No primary page with a funding total could be fetched. |
| mercury.com | legal_name | Mercury Technologies, Inc. | 2026-11-19 | https://mercury.com/legal/terms : "Mercury Technologies, Inc. and its affiliates (collectively, "Mercury," "we," or "us") welcome you." |
| mercury.com | hq_city | not graded | | No headquarters city is named (remote-first, offices in three cities). The company states single rounds, never a total. |
| mercury.com | ceo | Immad Akhund | 2026-05-20 | https://mercury.com/blog/series-d-announcement : "Co-founder and CEO of Mercury. (byline of the post, whose author is Immad Akhund)" |
| mercury.com | founded_year | 2017 | 2026-05-20 | https://mercury.com/blog/series-d-announcement : "Jason, Max, and I started Mercury in 2017." |
| mercury.com | employees_estimate | 1000 |  | https://mercury.com/about : "Our 1,000+ employees are all encouraged to question processes, voice their opinions, and pursue and recognize excellence." |
| mercury.com | total_funding_usd | not graded | | No headquarters city is named (remote-first, offices in three cities). The company states single rounds, never a total. |
| elevenlabs.io | legal_name | Eleven Labs Inc. | 2026-10-09 | https://elevenlabs.io/terms : "and Eleven Labs Inc." |
| elevenlabs.io | hq_city | not graded | | No headquarters is named (hubs in four cities). The funding total is the latest one the company itself states (February 2026). |
| elevenlabs.io | ceo | Mati Staniszewski | 2026-09-30 | https://elevenlabs.io/blog/tender-22bn : "Mati Staniszewski, cofounder and CEO of ElevenLabs" |
| elevenlabs.io | founded_year | 2022 | 2026-02-04 | https://elevenlabs.io/blog/series-d : "Founded in 2022, ElevenLabs began by developing a truly human-like AI text to speech model." |
| elevenlabs.io | employees_estimate | 800 | 2026-09-30 | https://elevenlabs.io/blog/tender-22bn : "There are now over 800 people at ElevenLabs, each of whom brings a unique blend of craft and passion." |
| elevenlabs.io | total_funding_usd | 781000000 | 2026-02-04 | https://elevenlabs.io/blog/series-d : "brings total funding to $781 million across five rounds since its founding in 2022" |
| retool.com | legal_name | Retool, Inc. | 2025-05-22 | https://docs.retool.com/legal : "© 2026 Retool, Inc." |
| retool.com | hq_city | San Francisco | 2025-09-25 | https://docs.retool.com/legal/privacy-policy : "Retool Inc., a US company based in San Francisco, California" |
| retool.com | ceo | David Hsu |  | https://retool.com/about : "Listen to our CEO, David Hsu, talk about the benefits and the perils of deciding to "go big,"" |
| retool.com | founded_year | 2017 |  | https://retool.com/careers : "Founded in 2017, Retool is where the promise of AI meets trusted enterprise governance." |
| retool.com | employees_estimate | not graded | | No primary page states a headcount or a funding total. |
| retool.com | total_funding_usd | not graded | | No primary page states a headcount or a funding total. |
