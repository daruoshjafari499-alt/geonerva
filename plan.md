# GeoNerva — Sprint 5 Part 2

## Scope
Implement the first incremental slice: Project Management, reusing the existing `projects`, `project_members`, `jurisdictions`, Supabase JWT/RLS path, and current Next.js app.

## Implementation
- Extend the existing FastAPI projects router with bounded listing, project detail, secure create, and update contracts.
- Use database RPC contracts for create/update so ownership comes from `auth.uid()` and the API does not implement a second authorization system.
- Add a responsive Persian Project Management page that uses the authenticated Supabase session and the real API; show database-capability errors explicitly.
- Preserve existing project fields and `stage` lifecycle. Do not invent persistence for mineral/location fields absent from the current schema; document the required future migration/RPC contract only.
- Keep existing ingestion, mapping, validation, target, and scientific routes unchanged except for navigation links.

## Project structure
- `services/api/app/routers/projects.py`: Project Management HTTP contracts and RLS-passthrough calls.
- `apps/web/app/projects/page.tsx`: authenticated project list, create, edit, and workspace entry UI.
- `docs/SPRINT5_PART2_PROJECT_MANAGEMENT_MIGRATION_DRAFT.sql`: non-executable database contract for ownership-safe RPCs.
- `services/api/tests/test_project_management.py`: local contract tests with synthetic mocked queries.

## Design
- **Design Movement:** calm scientific operations console with editorial data panels.
- **Core Principles:** evidence before claims; clear status language; progressive disclosure; RTL-first but LTR-safe.
- **Color Philosophy:** deep graphite for trust, mineral teal for active work, amber only for attention, and muted surfaces for dense data.
- **Layout Paradigm:** a left-anchored action rail with stacked project cards rather than a generic centered dashboard grid.
- **Signature Elements:** mineral-gradient header rule, status chips, and compact project metadata rows.
- **Interaction Philosophy:** every mutation has visible state and errors; inaccessible database capabilities are reported, never simulated.
- **Animation:** restrained 150ms opacity/translate transitions only for cards and status feedback.
- **Typography:** system sans stack with strong Persian readability; labels small and technical, headings compact.
- **Brand Essence:** a scientific project workspace for mine owners and geologists, grounded in provenance and uncertainty; clear, careful, practical.
- **Brand Voice:** "هر پروژه، یک فضای کاری قابل ردیابی." / "وضعیت داده را ببینید، سپس تحلیل کنید."
