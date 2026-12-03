# ADR-0004: No mining operational cost engine in core product

**Decision**: Drilling/equipment/labor/fuel/contractor/exploration-budget cost calculation is explicitly out of the core product. SaaS commercialization (orgs/plans/entitlements) is architected separately and is not affected by this exclusion; billing/payment implementation is deferred regardless.

**Context**: User directive section 3 — mining costs vary too much by region/time/contractor to be a defensible core feature; conflating it with commercialization was a documented risk of confusion.

**Alternatives**: Building a configurable regional cost module — rejected for now as scientifically/commercially indefensible without real market data partnerships; revisit only as an explicit future product decision.

**Consequences**: Recommendation engine outputs *what* technical action to consider and *why*, never *what it costs*.
