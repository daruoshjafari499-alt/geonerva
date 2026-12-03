# ADR-0005: Jurisdiction abstraction, not Iran-hardcoded

**Decision**: Organization to Project to Country to Jurisdiction to Regulatory Framework to Requirements to Workflow. Iran is the first implemented jurisdiction; the model is not hard-coded to it. The system manages documents/status/requirements/deadlines only — never claims legal authority to issue permits or make legal determinations.

**Context**: User directive section 4.

**Alternatives**: Iran-only hardcoded workflow (faster short-term, rejected — directly contradicts stated multi-jurisdiction future and would require a rewrite, not an extension, later).

**Consequences**: Regulatory tables carry a jurisdiction_id foreign key from day one, even though only Iran is populated initially.
