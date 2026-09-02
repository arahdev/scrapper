function runtimeValue(key: "VITE_LEAFLET_TILE_URL" | "VITE_LEAFLET_TILE_ATTRIBUTION") {
  const value =
    typeof window !== "undefined" ? window.__APP_CONFIG__?.[key] : undefined;
  return value && value.trim() ? value : undefined;
}

export const LEAFLET_TILE_URL =
  runtimeValue("VITE_LEAFLET_TILE_URL") ||
  import.meta.env.VITE_LEAFLET_TILE_URL ||
  "https://{s}.google.com/vt/lyrs=m&x={x}&y={y}&z={z}";

export const LEAFLET_TILE_ATTRIBUTION =
  runtimeValue("VITE_LEAFLET_TILE_ATTRIBUTION") ||
  import.meta.env.VITE_LEAFLET_TILE_ATTRIBUTION ||
  "";

export const LEAFLET_TILE_SUBDOMAINS = ["mt0", "mt1", "mt2", "mt3"];

export const LEAFLET_TILE_MAX_ZOOM = 20;
