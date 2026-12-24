# Portfolio Pipeline Guide

This repository uses a data-first pipeline (`portfolio/`) to maintain `README.md` and publish structured project metadata in `portfolio/projects.yaml` (which also feeds `babaolu.github.io`).

## Weekly Run vs. Local Full Run

| Mode | Command | Where it runs | What it updates |
| :--- | :--- | :--- | :--- |
| **Weekly** | `python -m portfolio weekly` (or `python update_profile.py`) | GitHub Actions & local | Syncs private repos when `PORTFOLIO_READ_TOKEN` is set (see below) and re-renders the PRIVATE block. Drafts new public repos (`source: auto`, `hidden: true`, `needs_review: true`, `approved: true`), refreshes dates/stack on existing `auto` entries, prints pending slugs (and writes `$GITHUB_STEP_SUMMARY` in CI), and updates **only** the block between `<!-- PORTFOLIO:PUBLIC:START -->` and `<!-- PORTFOLIO:PUBLIC:END -->` in `README.md`. Matches against both `repo_url` and `extra_links` so merged repos are not re-added. Never reads `portfolio/local/`, never changes the wording of private entries, and never changes the copy of `source: manual` entries (it only moves their `last_active` forward; see Dates). |
| **Review / Publish** | `python -m portfolio review` / `python -m portfolio publish <slug>` | Local machine only (refuses in `GITHUB_ACTIONS`) | `review` displays each pending `needs_review` entry alongside its repo README extract, description, and topics. `publish <slug>` leak-checks and sets `hidden: false`, `needs_review: false`, `source: manual`. |
| **Local full run** | `python -m portfolio render` | Local machine only (refuses in `GITHUB_ACTIONS`) | Deterministically re-renders the **entire** `README.md` from `portfolio/profile.yaml` and all approved projects in `portfolio/projects.yaml`: header, focus areas, `Flagship & Private Work` (`PRIVATE` block), `Open-Source Projects` (`PUBLIC` block), `Experience` (with `Education`), `Technical Skills`, and `Contact`. Use `--dry-run` to preview on stdout. |

## Private repositories (automatic)

The weekly run discovers private repositories by itself, so it behaves the same whichever machine you work from. Nothing is kept in a local list.

**One-time setup:** create a fine-grained token at GitHub → Settings → Developer settings → Fine-grained tokens (resource owner `babaolu`, **All repositories**, permissions **Contents: Read-only** and **Metadata: Read-only**) and save it as the `PORTFOLIO_READ_TOKEN` secret on this repo. Also save `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID` to get notices. Without the token, private sync is skipped.

**Each weekly run:**

- Every private repo **you own** is included by default. Repos owned by anyone else (client or organisation work) are included only if tagged `portfolio-include`.
- A repo tagged `portfolio-ignore` is left off; if it was auto-published, its entry is removed on the next run. Hand-written entries are never removed automatically (set `hidden: true` instead).
- Repos tagged `portfolio-group-<slug>` are merged into one project.
- Existing private entries are linked to their repos by repo id (`private_repo_ids`), or on first sight by slug: the same slug, or a repo slug starting with `<entry slug>-`. Linked entries only get dates and ids refreshed; their wording is never touched.
- Anything else is new: Gemini writes a redacted entry, a leak check blocks any private repo name, URL, secret or stray email, and it is published straight away as `source: auto`. More than 3 new projects in one run are held until you run `gh workflow run update-profile.yml -R babaolu/babaolu -f allow_bulk_private=true`.
- This repo's Actions logs are public, so the code never prints private repo names. Names, new entries, held items and errors go to your Telegram.

Tag a repo from any device: `gh repo edit OWNER/REPO --add-topic portfolio-ignore`.

The local `draft-private` / `approve` commands still work if you want to hand-write an entry first; they are no longer required.

## Dates

Weekly runs never change the wording of a `source: manual` entry, but they move `last_active` forward to the month of its latest push (never backward), for public entries and for linked private entries. Add `pin_dates: true` to an entry to freeze its dates.

## Project Fields (`portfolio/projects.yaml`)

- Required: `slug`, `title`, `visibility` (`public` \| `private`), `summary` (30–80 words), `highlights` (2–4 normally, up to 6 when `modules` is absent), `stack`, `category`, `started`/`last_active` (`YYYY-MM`), `featured`, `hidden`, `source` (`auto` \| `manual`), `approved`.
- Optional: `one_liner` (one sentence, max 22 words; shown on site cards and the CV, not rendered in README. Gemini drafts it for new projects and it is left out if missing or too long; the site then falls back to the first sentence of `summary`), `on_cv` (bool; `false` keeps the project off the CV, omitted = allowed; the website still shows it), `pin_dates` (bool), `private_repo_ids` (list of GitHub repo ids, written by the private sync), `priority` (integer, lower = earlier, omitted = last), `status` (`active` \| `ongoing` \| `prototype` \| `completed`), `needs_review` (bool), `live_url`, `extra_links` (`[{label, url}]`), `modules` (`[{name, description}]`), `role`, `architecture` (`{direction: LR|TB, nodes: [{id, label, detail, kind, planned?}], edges: [...]}` for site diagrams, not rendered in README), `media` (`[{type: video|image, src, poster?, alt, caption?}]` relative to `/media/<slug>/`, not rendered in README).

Weekly runs never change `one_liner`, `on_cv`, `media`, `architecture` or `priority` on an existing entry.

`portfolio/profile.yaml` also accepts these optional fields. Weekly runs never write to this file.

- `job_title`: shown on the site homepage, in its page title and on the CV.
- `short_intro`: used on the site homepage and CV in place of the full `intro`.
- `cv_exclude_skills` (list): terms removed from the skills and project stacks on the CV only; the website still shows them. Whole terms are matched, ignoring case and version numbers, so `C++` also removes `C++20` but not `C++ Builder`.

## Hand-writing a Private Project (optional)

Private repository metadata and drafts stay strictly inside the git-ignored `portfolio/local/` directory until you inspect and approve a redacted entry.

1. **Configure private sources (once per project or group):**
   Copy `portfolio/private_sources.example.yaml` to `portfolio/local/private_sources.yaml` and map either single repos (`owner/repo: slug`) or multi-repo groups. If the public title should use the repo's own name, add it to `allow_names`, otherwise the leak check blocks it:
   ```yaml
   your-org/private-repo-name: public-safe-slug

   flagship-platform:
     repos:
       - your-org/platform-api
       - your-org/platform-web
     allow_names:
       - "Allowed Public Name"
   ```

2. **Fetch telemetry and draft a redacted entry:**
   Ensure `GEMINI_API_KEY` is set (either exported in your shell or placed in a git-ignored `.env` at the repo root — local CLI runs load `.env` automatically without overriding existing env vars, and skip it whenever `GITHUB_ACTIONS` is set) and `GITHUB_TOKEN` or `gh auth login` is active, then run:
   ```bash
   python -m portfolio draft-private --slug public-safe-slug
   ```
   (Omit `--slug` to draft all slugs in `private_sources.yaml`.)
   Multi-repo groups are fetched into `portfolio/local/cache/<slug>.json` and combined into a single Gemini call (prioritizing READMEs, `docs/`/ADRs, schema/migration paths, and commit messages). The draft is written to `portfolio/local/drafts/<slug>.yaml`. `portfolio/projects.yaml` is not modified.

3. **Review and edit the draft:**
   Open `portfolio/local/drafts/<slug>.yaml` and verify the `title`, `status`, `summary`, optional `modules`, `highlights`, `stack`, `category`, optional `role`, `priority`, and `featured` flag. Confirm no unallowed client names, internal URLs, secrets, or repo names remain.

4. **Approve into `portfolio/projects.yaml`:**
   ```bash
   python -m portfolio approve public-safe-slug
   ```
   This displays the draft, runs `check` (the leak checker, respecting `allow_names`), merges the entry into `portfolio/projects.yaml` with `visibility: private`, `approved: true`, and `source: manual`, and prints the diff.

5. **Render the full `README.md`:**
   ```bash
   python -m portfolio render --dry-run   # preview
   python -m portfolio render             # write README.md (runs leak check first)
   ```

6. **Standalone leak check:**
   ```bash
   python -m portfolio check
   ```
