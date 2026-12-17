# Robotics Job Hunter

A personal job-search system that runs on GitHub Actions, even when your laptop is off. Every hour it collects jobs from public job APIs and company boards. It scores each job against your robotics profile, keeps an Excel database without duplicates, and publishes a dashboard on GitHub Pages. For strong matches it also prepares application packs.

It **never** applies for you, creates accounts, accepts declarations or sends email. Every "Apply" button opens the employer's own page.

```
collectors/            job sources (Adzuna, Arbeitnow, Remotive, Greenhouse, Lever, Ashby, Workable,
                       schema.org career pages, RSS) + HTTP client with retries & robots.txt
matching/              rule-based scorer, skills vocabulary, country & visa analysis
database/              JSON master store with duplicate detection, Excel builder
application_assistant/ CV version, projects, keywords, cover letter, email, interview prep
dashboard/             writes docs/data/*.json for the website
docs/                  the GitHub Pages site + robotics_jobs.xlsx + application packs
config/                profile.yaml (your skills) and settings.yaml (sources, scoring, locations)
data/                  jobs.json (master database), source_state.json, run_history.json
tests/                 collectors, matching, store/Excel and an end-to-end sample run
main.py                one search run
```

## One-time setup

### 1. Turn on GitHub Pages
Repository → **Settings → Pages** → under *Build and deployment*, set **Source** to **GitHub Actions**.

Free GitHub accounts only get Pages on **public** repositories. The site and `docs/robotics_jobs.xlsx` are then public too. Nothing personal is stored: `config/profile.yaml` lists skills and education only, and cover letters use `[Your Name]` / `[Phone]` placeholders.

### 2. Allow the workflow to push
Repository → **Settings → Actions → General → Workflow permissions** → choose **Read and write permissions** → Save.

### 3. Add API keys (Adzuna only; every other source needs no key)
1. Register free at <https://developer.adzuna.com/signup> and copy your **Application ID** and **Application Key**.
2. Repository → **Settings → Secrets and variables → Actions → New repository secret**:
   * Name `ADZUNA_APP_ID`, value = your application ID
   * Name `ADZUNA_APP_KEY`, value = your application key

Without these, Adzuna shows "needs credentials" on the dashboard and everything else still runs. **Adzuna is the main source of Indian jobs.** India is searched on every Adzuna run (every 3 hours) with 11 robotics search terms. The UK, Germany, Netherlands, US, Canada, Singapore, Australia and Switzerland are searched every second run. That's about 160 calls a day.

Indian robotics companies are also read directly from their public job boards, with no key needed: Skild AI and Bhindi Labs (Greenhouse), Botsync and Weekday client roles (Workable). Add more under `workable.accounts` or the Greenhouse/Lever/Ashby lists.

### 4. Run it the first time
**Actions → Robotics Job Search → Run workflow**. Tick *force* to make every source run immediately. After about 3-5 minutes:
* Dashboard: `https://abhijithpradeepkumar.github.io/Job_Hunter/`
* Excel: the **⬇ Excel** button on the dashboard, or `https://abhijithpradeepkumar.github.io/Job_Hunter/robotics_jobs.xlsx`

## Hourly automation
The schedule is the `cron` line in `.github/workflows/job_search.yml` (`17 * * * *` = every hour at :17 UTC). It is active as soon as the workflow file is on the default branch. To change the frequency, edit that line and `schedule_cron` in `config/settings.yaml` to match (e.g. `17 */3 * * *` for every 3 hours).

Notes:
* GitHub may start scheduled runs some minutes late at busy times.
* GitHub pauses schedules in repositories with **no activity for 60 days**. The hourly data commits count as activity, but if the schedule ever stops, re-enable it from the Actions tab.
* Each source has its own `min_interval_hours`, so the hourly run only calls a source when it is due. This keeps within rate limits.

## Excel workbook
`docs/robotics_jobs.xlsx` has the sheets ALL JOBS, HIGH MATCH (80+), INDIA, INTERNATIONAL, APPLICATION TRACKER and SKILL GAPS. Each sheet has filters, frozen headers, clickable links, and its last-update time in row 1.

**Your edits are kept.** Each run reads the existing workbook first:
* On **ALL JOBS**, only the green columns **My Status** and **My Notes** are yours. Set My Status to *To apply / Applied / Interview / …* and the job is added to the tracker automatically.
* **APPLICATION TRACKER** rows and columns are never changed by automation, only appended to.

To save your edits: download the workbook, edit it, then upload it back to the same path (`docs/robotics_jobs.xlsx`) with **Add file → Upload files** on GitHub. If you upload while a run is in progress, that run skips its commit rather than overwrite your file, and the next run picks up your version.

## Scoring (out of 100, no paid AI)
| Part | Points | How |
|---|---|---|
| Robotics relevance | 30 | robotics terms in the title (18) + density in the description (12); generic IT titles capped at 4 |
| Technical skills | 25 | skills found in the advert vs `profile.yaml` (skills under `learning:` count half) |
| Experience | 15 | parsed "N+ years"; 0-3 years scores full, senior titles capped |
| Education | 10 | MSc/BTech vs PhD requirements |
| Location / visa | 10 | country weights in `settings.yaml`; sponsorship stated +2, "authorisation required" caps at 2, required local language caps at 2 |
| Role quality | 10 | robotics focus, mentoring, salary shown, permanent vs contract |

Sponsorship has three statuses: **explicitly offered**, **unclear** (the advert doesn't say: the default), or **not offered / authorisation required**. It is only set to "offered" when the advert actually says so.

Jobs scoring under 35, or with almost no robotics content, are not stored.

## Application assistant
For each active job scoring at least `assistant_threshold` (70), the dashboard shows the recommended CV version, projects to highlight, CV keyword suggestions, a cover-letter draft, a short email draft, interview topics and skills to revise. A `.docx` pack is also generated in `docs/applications/`. All content comes from `config/profile.yaml`: skills you don't have are listed as preparation and never written into letters. Fill in the placeholders and check every draft before using it.

## Adding sources
* **Company on Greenhouse / Lever / Ashby:** add its board name under that source in `config/settings.yaml`. Boards that return 404 are listed on the dashboard's System status panel; remove those.
* **Official career page or university vacancies page** that publishes schema.org `JobPosting` data: add the URL under `career_pages.urls`. robots.txt is checked first.
* **RSS feed:** add it under `rss.feeds` (`- url: https://…` and optionally `company: …`).
* **New API:** subclass `BaseCollector` in `collectors/`, add it to `collectors/registry.py`, and add a config block.

There is no LinkedIn scraping, no login automation and no CAPTCHA handling.

## Running locally
```bash
pip install -r requirements.txt
python -m pytest -q
python main.py --sample --data-dir /tmp/rjh/data --docs-dir /tmp/rjh/docs   # offline demo
python main.py --force                                                     # real run
```

## Optional AI enhancement (not enabled)
Scoring is deliberately rule-based and free. To add an LLM later, call it only for jobs above `assistant_threshold` (a handful per day), with the key in a GitHub secret.
