# Babatunde Adeoti

Building LLM pipelines, evaluation systems, and AI-powered products end to end.

I build AI-powered products and LLM pipelines with explicit evaluation, verification, and guardrails. I own the product specification, system architecture, evaluation criteria, and testing, while directing AI coding agents to carry out most of the implementation. Recent systems include [learn-assist](https://github.com/babaolu/learn-assist), a verified textbook ingestion and testing pipeline, [MyG](https://github.com/babaolu/MyG), a LangGraph multi-agent system for Vulkan/C++ engineering, and [babaolu](https://github.com/babaolu/babaolu), a structured-JSON profile automation workflow. I hold a BSc in Chemical Engineering and an MSc in Biomedical Engineering, with a long-term focus on applying AI to engineering and biomedical problems.

## Core Focus Areas

**LLM Pipelines & Evaluation**
* Designed [learn-assist](https://github.com/babaolu/learn-assist) to test whether an automated pipeline can teach a scanned technical textbook chapter without the learner opening the source.
* Paired a local FastAPI OCR microservice with vision-model transcription and multi-stage verification checks to repair mangled mathematical notation in scanned PDFs.
* Built two-bucket item-bank tooling with dual-model cross-checks, difficulty screening against anchor items, blinding controls, and an offline test runner verified without models or network access.

**AI-Native Product Engineering & Guardrails**
* Designed the [babaolu](https://github.com/babaolu/babaolu) portfolio pipeline around schema-constrained Gemini JSON drafts, model fallbacks, and deterministic Jinja2 rendering instead of freeform LLM rewrites, with pre-write leak checks and private-repo discovery that never names a private repository in public logs.
* Designed [MyG](https://github.com/babaolu/MyG) (VulkanMind) with a LangGraph state graph, Qdrant + Graphify retrieval, SQLite checkpoints, and human-approved skill writebacks, and built [TerAI](https://github.com/babaolu/TerAI) in C++20 for Termux with optional in-process `llama.cpp` linkage.
* Operate an agent-directed engineering workflow across repositories using written specs, context manifests (`AGENTS.md`, `CLAUDE.md`), and verification gates to review and ship multi-language systems.

**Computer Vision**
* Built [3ill](https://github.com/babaolu/3ill) for the Meta Global AI Developer Hackathon, integrating Meta's SAM 3.1 segmentation stage (`pipeline/segment.py`) to isolate subjects or strip occluders from multi-phone captures.
* Combined SAM 3.1 masking with COLMAP sparse pose reconstruction, a cloud-GPU CUDA-COLMAP dense point-cloud baking script, and a Three.js frustum coverage viewer.

**Full-Stack Product Delivery**
* Shipped [clirt](https://github.com/babaolu/clirt) and its [Android client](https://github.com/babaolu/clirt-mobile) across SvelteKit 3/Svelte 5, Neon Postgres with Drizzle ORM, and Expo/React Native, sharing a `/api/v1` JSON API and Better Auth Google OAuth.
* Designed a shared pure SVG apparel renderer powering the browser drag-and-drop customizer, mobile slider previews, server-side order snapshots, Pusher Channels live cart sync, and Mailgun order confirmations.

**Native Graphics & On-Device Systems**
* Directed the architecture of [MobileCAD](https://github.com/babaolu/MobileCAD), a native Android 3D CAD application built on C++20, Vulkan 1.1–1.4, `NativeActivity`, Manifold CSG, architectural BIM primitives, and STEP/DXF/STL/OBJ exporters.
* Led setup of an on-device ARM64 Termux build, 16 KB page-alignment, and APK signing toolchain paired with GitHub Actions release packaging.

## Flagship & Private Work

<!-- PORTFOLIO:PRIVATE:START -->
### GracePlace Ibadan Management Platform · _Active_
_Private repository — details on request_

Built as solo technical lead, this multi-application church administration platform for GracePlace Ibadan pairs a switchable multi-provider LLM reporting pipeline with a congregation CRM, communications CMS, and public 3D site. Four frontend subdomains share a single Express/Supabase backend with PostgreSQL row-level security, a join-table permission model, and versioned GitHub Packages contracts.

* **LLM Reporting & Exports:** Switchable multi-provider AI report parsing and summarization across Anthropic Claude, Google Gemini, OpenRouter, and NVIDIA NIM, with automated reminders, Telegram alerts, and PDF/DOCX exports.
* **Follow-Up CRM & Visitor State Machine:** Tracks congregation transitions across prospect, visitor, and member categories with assignment states, nurture email workflows, duplicate field resolution, and an attendance-taking workspace limited to session setup, check-in checklists, and headcounts.
* **Communications & CMS:** Role-gated dashboard managing events, sermons, media galleries, blog posts, church details, and manager-approved email campaign templates on a shared Supabase backend.
* **Public 3D Homepage:** Marketing and post-login hub built with React Three Fiber and Three.js that delegates authentication to the shared platform cookie session.
* **Shared Auth, RBAC & Packages:** Cross-subdomain chunked cookie SSO on Supabase, a join-table permission model enforced at RLS and API layers, and shared `@graceplace/platform-kit` and `@graceplace/api-types` npm packages.

* Unified multi-subdomain architecture serving four React/TypeScript web applications from one Express API and 57+ Supabase PostgreSQL migrations.
* Automated HTTP and PostgreSQL SQL test suites covering permissions, duplicate person merges, email automations, and campaigns.

**Role:** Solo Technical Lead & Platform Architect  
**Stack:** TypeScript, React, Node.js, Express, Supabase, PostgreSQL, Anthropic Claude, Google Gemini, OpenRouter, NVIDIA NIM, React Three Fiber, Three.js, Tailwind CSS, GitHub Packages

### JobMe · _Active_
_Private repository — details on request_

JobMe is a personal job-search agent that runs on scheduled GitHub Actions jobs with a Postgres store and free-tier LLM APIs. It collects remote listings from job boards and company applicant-tracking systems, filters them in code for age, location eligibility and role fit, scores the survivors with an LLM, and drafts tailored CVs that a model from a different family audits against a fixed candidate profile. Applications stay manual.

* A deterministic gate (listing age, location eligibility, role family) runs before any model call, backed by a fixed evaluation set checked in CI.
* Aggregator listings are matched back to the employer's own Greenhouse, Lever, Ashby, Workable or SmartRecruiters posting, location is re-checked at the source, and roles missing from a known board are flagged as likely closed.
* CV and cover-note drafts are grounded in one profile file. A rule-based audit rejects numbers, skills, dates or authorship claims the profile does not support, and an LLM auditor from a different model family reviews the rest.
* Failure handling is explicit, with per-job isolation, a daily LLM call budget, and deferral rather than falling back to a weaker model. Drafts that fail only the LLM audit are delivered marked for human review.
* Every eligible role reaches Telegram as a card with live CV status, apply and skip controls, and a daily summary. Submitting an application is always left to the user.
* The test suite runs against a real Postgres service in CI, including a check that status values in code match the database constraints.

**Role:** Designer & Technical Director (implementation by AI coding agents)  
**Stack:** Python, PostgreSQL (Neon), psycopg, Pydantic, httpx, GitHub Actions, NVIDIA NIM, Google Gemini API, Typst, Telegram Bot API

### NeuroTrade · _Ongoing_
_Private repository — details on request_

Designing and testing an experimental multi-asset trading automation system built around a four-agent LangGraph state graph and a 10-model ensemble combining ML models (LSTM, Random Forest, XGBoost, LightGBM) with statistical (Kalman filter), reinforcement-learning (Q-learning) and rule-based technical signals. Currently in active development and testing across demo/paper brokers, it pairs MetaTrader 5 and Alpaca execution with an adaptive controller, watchlist scanner, Streamlit dashboard, and Telegram logging.

* Four-agent LangGraph state graph coordinating strategy research, lifecycle management across the 10-model ensemble, regime monitoring, and order routing.
* Adaptive threshold controller dynamically clamping confidence cutoffs, penalizing underperforming models, and triggering cooldown halts on consecutive losses or drawdown limits.
* Master watchlist scanner (~74 symbols) and dual-broker layer supporting MetaTrader 5 (forex/metals/energies) and Alpaca (stocks/crypto) alongside Alpha Vantage earnings-window and sentiment filters.
* Operational tooling including a Streamlit monitoring dashboard, Telegram bot status/error log commands, heartbeat health monitoring, and a walk-forward backtesting harness.
* Packaged with Windows-service installation scripts and shadow-mode logging for controlled offline and paper-broker testing.

**Stack:** Python, LangGraph, TensorFlow, scikit-learn, XGBoost, LightGBM, MetaTrader 5 API, Alpaca API, Alpha Vantage API, Streamlit, Telegram Bot API
<!-- PORTFOLIO:PRIVATE:END -->

## Open-Source Projects

<!-- PORTFOLIO:PUBLIC:START -->
### [learn-assist](https://github.com/babaolu/learn-assist) · [Predecessor (book2Lecture)](https://github.com/babaolu/book2Lecture)
Designed an empirical tutoring and evaluation pipeline to test whether learners can master a scanned technical textbook chapter without reading the source, targeting Chapter 3 of Liang & Lauterbur on MRI signal generation. A local OCR microservice and vision models transcribe and verify mangled math scans before generating isolated item-banks and running offline assessments.

* Derived from `book2Lecture`, carrying forward its decoupled FastAPI local OCR microservice for offline LaTeX/math PDF transcription.
* Stage 1 math-PDF ingestion combining vision-model transcription with three-way comparison, equation/section sequence checks, and cross-model spot verification.
* Two-bucket assessment tooling separating end-of-chapter book problems from multi-concept transfer items with difficulty screening.
* Dual-model cross-checking, blinding controls, freeze integrity checks, and an offline test runner verified without models or network.

**Stack:** Python, FastAPI OCR Microservice, Vision Models

### [MyG (VulkanMind)](https://github.com/babaolu/MyG)
Designed and built VulkanMind, a local multi-agent AI system for Vulkan-Hpp/VMA graphics and C++ systems engineering. A LangGraph state graph routes queries across platform detection, dual Qdrant/Graphify knowledge retrieval, code generation, and validation-backed debugging, with SQLite checkpoints and human-approved skill writebacks.

* Deterministic LangGraph workflow (`platform_intelligence`, `router`, `knowledge_retrieval`, `code_generation`, `debugger`) backed by SQLite checkpoints.
* Dual-path RAG combining metadata-filtered Qdrant vector queries (GPU vendor, OS, Vulkan version) with a Graphify AST/code knowledge graph and LlamaParse PDF ingestion.
* Provider-agnostic `LLMClient` layer supporting Anthropic, OpenAI, Gemini REST, and Ollama, exposed via FastAPI and an interactive shell.
* Guarded self-improvement loop extracting reusable Vulkan-Hpp/VMA fix procedures from execution traces with explicit human-approval endpoints.

**Stack:** Python, LangGraph, FastAPI, Qdrant, SQLite, LlamaParse, Graphify

### [TerAI](https://github.com/babaolu/TerAI)
Led the native ARM64 C++20 rewrite of TerAI, a terminal AI assistant for Termux using direct `libcurl` HTTP/SSE/NDJSON streaming with zero provider SDKs. It supports cloud providers, local Ollama, and optional in-process `llama.cpp` (`libllama.so`) linkage alongside a ReAct tool loop, token optimizer, and background Ollama code-improvement daemon.

* Direct `libcurl` providers for Anthropic, Gemini, OpenAI-compatible endpoints (OpenAI, OpenRouter, HuggingFace, NVIDIA NIM), and local Ollama.
* Optional `TERAI_ENABLE_LLAMA_CPP` build linking `libllama.so` in-process (`LocalLlamaProvider`) with persistent context and KV-cache prefix reuse.
* Hermes-style ReAct agent loop (`shell`, `filesystem`, `web_search`), code-fence-aware token optimizer, and `fork()`/`setsid()` background Ollama code-improvement daemon.

**Stack:** C++, CMake, libcurl, llama.cpp, Ollama, Termux

### [babaolu](https://github.com/babaolu/babaolu)
Designed an AI-assisted portfolio pipeline pairing structured Gemini JSON drafting with deterministic Jinja2 rendering and automated leak checks. A weekly GitHub Actions workflow collects repository metadata and recent commits, discovers new private projects through a read-only token, drafts redacted entries under a JSON response schema, and updates marker-bounded README sections while protecting hand-written entries.

* Automatic private-repo discovery with redacted drafting, repo-id linking, topic-based opt-out, a bulk-publish hold, and public Actions logs that never name a private repository.
* Structured Gemini JSON drafting with model fallbacks, request timeouts, and deterministic Jinja2 rendering into marker-bounded README sections.
* Pre-write leak checks blocking private repo names, unknown GitHub URLs, stray emails, secrets, IP addresses, and localhost references.

**Stack:** Python, GitHub Actions, Google Gemini API, Jinja2, PyYAML

### [clirt](https://github.com/babaolu/clirt) · [Live](https://clirt-delta.vercel.app) · [Android App (clirt-mobile)](https://github.com/babaolu/clirt-mobile)
Designed and shipped a cross-platform custom T-shirt e-commerce product for Nigeria across a SvelteKit 3/Svelte 5 web app and an Expo/React Native Android client. A shared pure SVG renderer drives browser drag-and-drop previews, Android `react-native-svg` previews, and server-side order snapshots, backed by a `/api/v1` API, Drizzle ORM, and Neon Postgres.

* Interactive web customizer (drag, touch, arrow-key positioning, 6 self-hosted fonts, 4 text effects) paired with a slider-driven Android app sharing the same renderer.
* Shared server service layer backing web form actions and `/api/v1` mobile endpoints with integer-kobo pricing and atomic Drizzle batch orders.
* Better Auth Google OAuth across web and mobile (`@better-auth/expo` + SecureStore), Pusher Channels live cart sync, Mailgun emails, and pay-on-delivery across 36 Nigerian states plus the FCT.

**Stack:** TypeScript, SvelteKit, Svelte, React Native, Expo, Drizzle ORM, Neon Postgres, Better Auth, Pusher Channels, Mailgun

### [3ill](https://github.com/babaolu/3ill)
Built for the Meta Global AI Developer Hackathon, 3ill is a multi-phone 3D scene reconstruction prototype. Multiple phones upload scene photos through a browser capture page to a Python aggregator server, where Meta's SAM 3.1 isolates subjects or strips occluders before COLMAP estimates camera poses and a cloud GPU script bakes dense point clouds.

* Stdlib-only Python session server paired with browser capture and Three.js orbit/frustum coverage pages.
* Meta SAM 3.1 segmentation stage (`pipeline/segment.py`) supporting occluder removal and subject masking before fusion.
* COLMAP sparse pose estimation plus cloud-GPU CUDA-COLMAP dense point-cloud baking and frustum blind-spot visualization.
* Placement guidance v1 (`pipeline/guide.py`) computing next-best-view hints from registered camera poses (walk-around gap over existing views vs. overhead 3D gap), following reconstruction rather than the live stream.

**Stack:** Python, COLMAP, CUDA, SAM 3.1, Three.js, HTML, Shell
<!-- PORTFOLIO:PUBLIC:END -->

## Experience

### Platform Engineer (Volunteer) — GracePlace Ibadan (Jun 2026 – Present)

Solo technical lead designing and shipping a multi-application church management platform on a shared Supabase backend and cross-subdomain React/TypeScript frontends.

* Directed multi-provider LLM report parsing and summarization alongside shared RBAC, follow-up CRM, CMS, and public 3D site modules.
* Maintained shared auth, permission hooks, design tokens, and typed API contracts as versioned GitHub Packages consumed across repositories.

### Independent Software & AI Engineer — Self-Employed (Jun 2026 – Present)

Designed and delivered full-stack web products and automated client systems using agent-directed implementation and end-to-end test suites.

* Directed delivery of a multi-tenant PWA quotation, invoice, and receipt system for a catering business with PDF, PNG, and Word exports and Playwright end-to-end verification.
* Delivered custom event and tribute web applications in Svelte 5, Vite, HTML, and JavaScript.

### Software Engineering Intern — HNG Internship (Sep 2026 – Oct 2026)

Delivered full-stack web, mobile, and team product features across final-stage cohort sprints.

* Contributed to team product work on the Zedu multi-client platform across the Zedu-Endor and upstream zedu-hng repositories.
* Designed and led delivery of the full-stack custom T-shirt e-commerce web and Android platform ([Clirt](https://clirt-delta.vercel.app)) with SvelteKit, Drizzle ORM, Expo, and Pusher Channels.

### Software Engineering Intern — HNG Internship (Apr 2026 – May 2026)

Completed backend and DevOps cohort tasks covering API security, relational data modeling, and team service integration.

* Delivered REST API services with GitHub OAuth (PKCE), JWT/refresh tokens, RBAC, CSRF protection, rate limiting, and PostgreSQL persistence (`HNG_c14BE0`).
* Contributed Supabase-backed meals API endpoints to the `CAYA-HQ/Naija_Eats` team backend.

### Education

* **MSc Biomedical Engineering**, University of Ibadan (Completed Nov 2026)
* **Software Engineering Programme**, ALX (Completed Nov 2024)
* **BSc Chemical Engineering**, Obafemi Awolowo University (Completed 2021)

## Technical Skills

**LLM Pipelines, Agents & Evaluation:** LangGraph, Multi-Provider LLM Clients (Anthropic, Gemini, OpenRouter, NVIDIA NIM), Google Gemini API, Structured JSON Schemas, Vision-Model Transcription, Dual-Model Verification, Qdrant, llama.cpp, LlamaParse, Prompt & Guardrail Design, Agent-Directed Development, FastAPI OCR Microservices

**Computer Vision & 3D:** Meta SAM 3.1, COLMAP, CUDA, React Three Fiber, Three.js

**Languages:** Python, TypeScript, JavaScript, C++, Svelte, SQL, Shell, HTML, CSS, CMake, Slang

**Web, Mobile & Data Infrastructure:** Supabase, SvelteKit, React, React Native, Expo, FastAPI, Streamlit, Drizzle ORM, Neon Postgres, SQLite, Better Auth, Pusher Channels, Mailgun, MetaTrader 5 & Alpaca APIs, Playwright, Vercel, Jinja2, PyYAML, GitHub Actions

**Native Graphics & On-Device Systems:** Vulkan 1.1–1.4, Cook-Torrance GGX PBR, Manifold CSG, Android NDK, Termux

## Contact

[Portfolio](https://babaolu.github.io) | [Email](mailto:babaolu98@gmail.com) | [LinkedIn](https://www.linkedin.com/in/babatunde-adeoti-1614b2b9/)
