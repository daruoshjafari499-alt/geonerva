# CLAUDE.md — Working Rules for this Repository

This file governs how any AI assistant (or developer) should work on this codebase.

## Before changing anything
1. Read `docs/ARCHITECTURE.md`, `docs/DATA_MODEL.md`, and the relevant `docs/adr/*.md` first.
2. Inspect existing code — do not assume a file exists or guess its contents.
3. Do not rewrite working modules without an ADR justifying it.

## Development discipline
- Small, incremental commits. No big-bang rewrites.
- Every significant change needs: what changed, why, files touched, DB/API impact, tests, rollback plan (see Sprint report format in `docs/ROADMAP.md`).
- Update documentation in the same change, not "later".
- Never invent API credentials, external integration behavior, or test results. If an integration hasn't been tested, say so explicitly.
- Never commit secrets. `.env` is gitignored; only `.env.example` (placeholders) is committed.

## Decision authority (per Development Directive)
- **Standard, reversible, industry-standard architecture decisions**: decide directly, record the reasoning as an ADR in `docs/adr/`, proceed.
- **Irreversible, high-risk, or business/commercial decisions**: stop and ask the user a specific, scoped question — never a vague "what do you want here?".

## Scientific integrity (non-negotiable)
- Never fabricate geological evidence, assay values, drilling results, or resources.
- Never claim a resource is established without the appropriate study.
- Insufficient data → say "INSUFFICIENT DATA" + what's missing + why it matters + what would reduce uncertainty.
- Every algorithm in `docs/AI_ARCHITECTURE.md`'s registry has a validation status: `implemented / validated / experimental / not sufficiently validated`. Never present an experimental algorithm's output as validated.

## Cost engine boundary
- No local mining operational cost estimation (drilling, equipment, labor, fuel, contractor pricing) in the core product — ever, unless the user explicitly changes this directive.
- SaaS commercialization (orgs, plans, entitlements) is a separate, later concern from mining economics. Billing/payment is not implemented in early sprints.
