"use client";

// Sprint 3 / Part 4 -- GIS Project Intelligence Foundation, minimal Web UI.
//
// Library choice: MapLibre GL JS -- open-source (no API key/vendor lock-in,
// unlike Mapbox GL JS which it was forked from), renders GeoJSON directly
// (which is exactly what every GIS API endpoint in this Part returns),
// and is the library already named as the project's preference in the
// directive. No architecture-specific reason existed to pick anything else.
//
// This is a foundation, not a full GIS: pan/zoom/layer-toggle/click-detail
// only. No drawing tools, no editing, no spatial analysis UI -- consistent
// with the API layer, which is read-mostly (the one write endpoint,
// spatialize, is a backend materialization step, not something this page
// exposes as a user action).

import { useEffect, useRef, useState } from "react";
import maplibregl from "maplibre-gl";
import "maplibre-gl/dist/maplibre-gl.css";
import { createClient } from "@/lib/supabase";

type LayerKey = "spatial_objects" | "samples" | "drillhole_collars";

const LAYER_LABELS_FA: Record<LayerKey, string> = {
  spatial_objects: "اشیاء مکانی پروژه",
  samples: "نمونه‌ها",
  drillhole_collars: "سر گمانه‌های حفاری",
};

type FeatureProperties = Record<string, unknown>;

export default function ProjectMapPage({ params }: { params: { projectId: string } }) {
  const mapContainer = useRef<HTMLDivElement>(null);
  const mapRef = useRef<maplibregl.Map | null>(null);
  const supabase = createClient();

  const [layerVisibility, setLayerVisibility] = useState<Record<LayerKey, boolean>>({
    spatial_objects: true,
    samples: true,
    drillhole_collars: true,
  });
  const [layerCounts, setLayerCounts] = useState<{ samples: number; drillhole_collars: number; spatial_objects: Record<string, number> } | null>(null);
  const [selectedFeature, setSelectedFeature] = useState<FeatureProperties | null>(null);
  const [professionalMode, setProfessionalMode] = useState(false);
  const [status, setStatus] = useState<"loading" | "loaded" | "error" | "empty">("loading");

  async function authHeader() {
    const {
      data: { session },
    } = await supabase.auth.getSession();
    return session ? { Authorization: `Bearer ${session.access_token}` } : null;
  }

  async function fetchLayer(path: string) {
    const headers = await authHeader();
    if (!headers) throw new Error("no_session");
    const res = await fetch(`${process.env.NEXT_PUBLIC_API_URL}/api/v1/projects/${params.projectId}/gis/${path}`, { headers });
    if (!res.ok) throw new Error(`gis_fetch_failed:${path}`);
    return res.json();
  }

  useEffect(() => {
    if (!mapContainer.current || mapRef.current) return;

    const map = new maplibregl.Map({
      container: mapContainer.current,
      // Open, no-API-key basemap style -- swap for the project's preferred
      // provider later; not an architectural decision this Part needs to lock in.
      style: "https://demotiles.maplibre.org/style.json",
      center: [0, 0],
      zoom: 1,
    });
    mapRef.current = map;

    map.on("load", async () => {
      try {
        const [objects, samples, collars, layers] = await Promise.all([
          fetchLayer("spatial-objects"),
          fetchLayer("samples"),
          fetchLayer("drillhole-collars"),
          fetchLayer("layers"),
        ]);
        setLayerCounts(layers);

        const sources: Record<LayerKey, GeoJSON.FeatureCollection> = {
          spatial_objects: objects,
          samples,
          drillhole_collars: collars,
        };

        const totalFeatures = Object.values(sources).reduce((sum, fc) => sum + (fc.features?.length ?? 0), 0);
        if (totalFeatures === 0) {
          setStatus("empty");
        } else {
          setStatus("loaded");
        }

        (Object.keys(sources) as LayerKey[]).forEach((key) => {
          map.addSource(key, { type: "geojson", data: sources[key] });
          map.addLayer({
            id: key,
            type: "circle",
            source: key,
            paint: {
              "circle-radius": key === "drillhole_collars" ? 5 : 4,
              "circle-color": key === "samples" ? "#2563eb" : key === "drillhole_collars" ? "#dc2626" : "#16a34a",
              "circle-stroke-width": 1,
              "circle-stroke-color": "#fff",
            },
          });
          map.on("click", key, (e) => {
            const feature = e.features?.[0];
            if (feature) setSelectedFeature(feature.properties as FeatureProperties);
          });
          map.on("mouseenter", key, () => (map.getCanvas().style.cursor = "pointer"));
          map.on("mouseleave", key, () => (map.getCanvas().style.cursor = ""));
        });

        // fit to data if any features exist
        const allCoords = Object.values(sources)
          .flatMap((fc) => fc.features ?? [])
          .filter((f) => f.geometry?.type === "Point")
          .map((f) => (f.geometry as GeoJSON.Point).coordinates as [number, number]);
        if (allCoords.length > 0) {
          const bounds = allCoords.reduce(
            (b, c) => b.extend(c),
            new maplibregl.LngLatBounds(allCoords[0], allCoords[0])
          );
          map.fitBounds(bounds, { padding: 50, maxZoom: 14 });
        }
      } catch (err) {
        setStatus("error");
      }
    });

    return () => {
      map.remove();
      mapRef.current = null;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [params.projectId]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    (Object.keys(layerVisibility) as LayerKey[]).forEach((key) => {
      if (map.getLayer(key)) {
        map.setLayoutProperty(key, "visibility", layerVisibility[key] ? "visible" : "none");
      }
    });
  }, [layerVisibility]);

  return (
    <main style={{ display: "flex", height: "100vh", fontFamily: "sans-serif" }} dir="rtl">
      <aside style={{ width: "280px", padding: "1rem", borderLeft: "1px solid #ddd", overflowY: "auto" }}>
        <h2>نقشه پروژه</h2>

        <label style={{ display: "block", marginBottom: "1rem" }}>
          <input type="checkbox" checked={professionalMode} onChange={(e) => setProfessionalMode(e.target.checked)} />
          {" "}حالت حرفه‌ای (نمایش جزئیات فنی)
        </label>

        <h3>لایه‌ها</h3>
        {(Object.keys(LAYER_LABELS_FA) as LayerKey[]).map((key) => (
          <label key={key} style={{ display: "block", marginBottom: "0.25rem" }}>
            <input
              type="checkbox"
              checked={layerVisibility[key]}
              onChange={(e) => setLayerVisibility((p) => ({ ...p, [key]: e.target.checked }))}
            />
            {" "}{LAYER_LABELS_FA[key]}
            {layerCounts && key === "samples" && ` (${layerCounts.samples})`}
            {layerCounts && key === "drillhole_collars" && ` (${layerCounts.drillhole_collars})`}
          </label>
        ))}

        {status === "loading" && <p>در حال بارگذاری نقشه ...</p>}
        {status === "error" && <p>خطا در بارگذاری داده‌های مکانی.</p>}
        {status === "empty" && (
          <p>
            هنوز داده‌ی مکانی قابل نمایشی برای این پروژه وجود ندارد. اگر مختصات وارد شده ولی روی نقشه نیست، ممکن است
            سیستم مرجع مختصات (CRS) آن مشخص نشده باشد.
          </p>
        )}

        {selectedFeature && (
          <div style={{ marginTop: "1rem", padding: "0.5rem", background: "#f5f5f5", borderRadius: "4px" }}>
            <h4>جزئیات</h4>
            {!professionalMode ? (
              <div>
                <div>شناسه: {String(selectedFeature.sample_id ?? selectedFeature.hole_id ?? selectedFeature.name ?? "—")}</div>
                <div>نوع: {String(selectedFeature.object_type ?? (selectedFeature.sample_id ? "نمونه" : "سر گمانه"))}</div>
                <div>
                  منبع داده: {selectedFeature.dataset_id ? "از فایل بارگذاری‌شده" : selectedFeature.human_reason ? "ثبت دستی" : "نامشخص"}
                </div>
              </div>
            ) : (
              <pre style={{ fontSize: "0.75em", whiteSpace: "pre-wrap" }}>{JSON.stringify(selectedFeature, null, 2)}</pre>
            )}
          </div>
        )}
      </aside>
      <div ref={mapContainer} style={{ flex: 1 }} />
    </main>
  );
}
