# INTEGRATIONS.md — Capability Registry & Adapters

## Pattern
```
Capability  →  Tool Registry  →  Adapter  →  External Software
```
No capability is hard-bound to one vendor. `3D Geological Modelling`, for example, can route to Leapfrog, Datamine, Micromine, Vulcan, GOCAD, or an internal engine — selected by data compatibility, availability, and workflow fit, never by cost.

## MVP scope
Only what the MVP loop (data → validation → evidence → target → next action) needs:
- **File-based import/export**: GeoJSON, GeoPackage, CSV, standard raster, DXF, KML/KMZ, shapefile.
- **QGIS**: read/write standard formats (no live API dependency required for MVP).

Everything else (Leapfrog/Datamine/Micromine/Vulcan/GOCAD adapters, live geophysical software links, drone/LiDAR pipelines) is registered as a **planned capability** in `integrations/<tool>/README.md` with its interoperability path, but not built until a real project needs it.

## Adapter contract (all adapters implement this)
`import(file) -> normalized internal model`
`export(internal model) -> file`
`capabilities() -> list of supported operations`
No adapter reverse-engineers or bypasses licensing — file/API only, documented and reproducible.

## Registered capabilities (Sprint 0)
| Capability | Candidate tools | MVP status |
|---|---|---|
| GIS mapping/analysis | QGIS, ArcGIS, internal PostGIS | internal + QGIS file interop |
| 3D geological modelling | Leapfrog, Datamine, Micromine, Vulcan, GOCAD | not in MVP — planned |
| Geophysics processing | specialized tools | not in MVP — planned |
| Remote sensing | Python/open-source stack | internal (MVP) |
| Drillhole/assay management | mining DBs, structured CSV/Excel | internal (MVP) |
| Photogrammetry/LiDAR | specialized tools | not in MVP — planned |
| Mine planning | Datamine, Micromine, Vulcan | not in MVP — planned |
