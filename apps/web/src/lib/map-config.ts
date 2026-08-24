function runtimeValue(key: "VITE_LEAFLET_TILE_URL" | "VITE_LEAFLET_TILE_ATTRIBUTION") {
  const value =
    typeof window !== "undefined" ? window.__APP_CONFIG__?.[key] : undefined;
  return value && value.trim() ? value : undefined;
}

export const LEAFLET_TILE_URL =
  runtimeValue("VITE_LEAFLET_TILE_URL") ||
  import.meta.env.VITE_LEAFLET_TILE_URL ||
  "https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png";

export const LEAFLET_TILE_ATTRIBUTION =
  runtimeValue("VITE_LEAFLET_TILE_ATTRIBUTION") ||
  import.meta.env.VITE_LEAFLET_TILE_ATTRIBUTION ||
  '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors';
