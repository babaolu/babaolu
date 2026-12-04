# Portfolio Pipeline Guide

This repository uses a data-first pipeline (`portfolio/`) to maintain `README.md` and publish structured project metadata in `portfolio/projects.yaml` (which also feeds `babaolu.github.io`).

## Weekly Run vs. Local Full Run

| Mode | Command | Where it runs | What it updates |
| :--- | :--- | :--- | :--- |
| **Weekly (public-only)** | `python -m portfolio weekly` (or `python update_profile.py`) | GitHub Actions & local | Drafts new public repos (`source: auto`, `hidden: true`, `needs_review: true`, `approved: true`), refreshes dates/stack on existing `auto` entries, prints pending slugs (and writes `$GITHUB_STEP_SUMMARY` in CI), and updates **only** the block between `<!-- PORTFOLIO:PUBLIC:START -->` and `<!-- PORTFOLIO:PUBLIC:END -->` in `README.md`. Matches against both `repo_url` and `extra_links` so merged repos are not re-added. Never reads `portfolio/local/` and never touches `source: manual` or `visibility: private` entries. |
| **Review / Publish** | `python -m portfolio review` / `python -m portfolio publish <slug>` | Local machine only (refuses in `GITHUB_ACTIONS`) | `review` displays each pending `needs_review` entry alongside its repo README extract, description, and topics. `publish <slug>` leak-checks and sets `hidden: false`, `needs_review: false`, `source: manual`. |
| **Local full run** | `python -m portfolio render` | Local machine only (refuses in `GITHUB_ACTIONS`) | Deterministically re-renders the **entire** `README.md` from `portfolio/profile.yaml` and all approved projects in `portfolio/projects.yaml`: header, focus areas, `Flagship & Private Work` (`PRIVATE` block), `Open-Source Projects` (`PUBLIC` block), `Experience` (with `Education`), `Technical Skills`, and `Contact`. Use `--dry-run` to preview on stdout. |

## Project Fields (`portfolio/projects.yaml`)

- Required: `slug`, `title`, `visibility` (`public` \| `private`), `summary` (30–80 words), `highlights` (2–4 normally, up to 6 when `modules` is absent), `stack`, `category`, `started`/`last_active` (`YYYY-MM`), `featured`, `hidden`, `source` (`auto` \| `manual`), `approved`.
- Optional: `priority` (integer, lower = earlier, omitted = last), `status` (`active` \| `ongoing` \| `prototype` \| `completed`), `needs_review` (bool), `live_url`, `extra_links` (`[{label, url}]`), `modules` (`[{name, description}]`), `role`, `architecture` (`{direction: LR|TB, nodes: [{id, label, detail, kind, planned?}], edges: [...]}` for site diagrams, not rendered in README), `media` (`[{type: video|image, src, poster?, alt, caption?}]` relative to `/media/<slug>/`, not rendered in README).

## Adding, Approving, and Rendering a Private Project

Private repository metadata and drafts stay strictly inside the git-ignored `portfolio/local/` directory until you inspect and approve a redacted entry.

1. **Configure private sources (once per project or group):**
   Copy `portfolio/private_sources.example.yaml` to `portfolio/local/private_sources.yaml` and map either single repos (`owner/repo: slug`) or multi-repo groups:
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
