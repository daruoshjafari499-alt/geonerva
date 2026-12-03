# ADR-0006: Integration Hub via Capability -> Tool Registry -> Adapter

**Decision**: All external mining software integration goes through a Capability Registry (what needs doing) -> Tool Registry (candidate tools) -> Adapter (concrete import/export/API implementation). MVP ships only file-based interoperability for QGIS-class tools; commercial tools without public APIs (Leapfrog, Datamine, Micromine, Vulcan, GOCAD) are registered as planned capabilities, not built.

**Context**: User directive section 5 — architecture must exist now, but building every adapter now is wasted effort ahead of real demand, and full automation of licensed commercial tools risks licensing violations.

**Alternatives**: Hardcoding one "primary" vendor — explicitly rejected by the original spec and the directive.

**Consequences**: integrations/<tool>/README.md documents the planned capability + interoperability path for each unbuilt adapter so the registry is discoverable even before implementation.
