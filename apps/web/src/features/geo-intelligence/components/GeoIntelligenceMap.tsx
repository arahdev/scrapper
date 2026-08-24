import { useEffect, useMemo, useState } from "react";
import { Card, Tag, Typography } from "antd";
import { CircleMarker, GeoJSON, MapContainer, Popup, TileLayer, Tooltip, useMapEvents } from "react-leaflet";
import "leaflet/dist/leaflet.css";
import type { Map as LeafletMap } from "leaflet";
import type { GeoJsonObject } from "geojson";

import { LEAFLET_TILE_ATTRIBUTION, LEAFLET_TILE_URL } from "../../../lib/map-config";
import type { GeoPointItem, GeoRegionItem, GeoRegionLevel } from "../../../lib/api";

const { Text } = Typography;

type GeoIntelligenceMapProps = {
  regions: GeoRegionItem[];
  points: GeoPointItem[];
  level: GeoRegionLevel;
  loading?: boolean;
  pointsLoading?: boolean;
  pointsError?: string | null;
  selectedRegionCode?: string | null;
  onViewportChange?: (viewport: GeoMapViewport) => void;
  onRegionSelect?: (region: GeoRegionItem) => void;
};

export const DETAIL_ZOOM_THRESHOLD = 7;

export type GeoMapViewport = {
  north: number;
  south: number;
  east: number;
  west: number;
  zoom: number;
  canShowDetails: boolean;
};

function emitViewport(map: LeafletMap, onViewportChange?: (viewport: GeoMapViewport) => void) {
  if (!onViewportChange) {
    return;
  }
  const bounds = map.getBounds();
  const zoom = map.getZoom();
  onViewportChange({
    north: bounds.getNorth(),
    south: bounds.getSouth(),
    east: bounds.getEast(),
    west: bounds.getWest(),
    zoom,
    canShowDetails: zoom >= DETAIL_ZOOM_THRESHOLD,
  });
}

function ViewportTracker({
  onViewportChange,
  onZoomChange,
}: {
  onViewportChange?: (viewport: GeoMapViewport) => void;
  onZoomChange: (zoom: number) => void;
}) {
  const map = useMapEvents({
    moveend() {
      emitViewport(map, onViewportChange);
    },
    zoomend() {
      onZoomChange(map.getZoom());
      emitViewport(map, onViewportChange);
    },
  });

  useEffect(() => {
    onZoomChange(map.getZoom());
    emitViewport(map, onViewportChange);
  }, [map, onViewportChange, onZoomChange]);

  return null;
}

function regionRadius(contentCount: number) {
  return Math.max(7, Math.min(34, Math.sqrt(Math.max(contentCount, 1)) * 4));
}

function pointRadius(point: GeoPointItem) {
  if (point.map_resolution === "POI") {
    return 5;
  }
  if (point.map_resolution === "STREET") {
    return 4;
  }
  return 3;
}

function regionFillOpacity(contentCount: number, maxContentCount: number) {
  if (maxContentCount <= 0) {
    return 0.12;
  }
  return Math.max(0.16, Math.min(0.58, 0.12 + (contentCount / maxContentCount) * 0.46));
}

function regionBoundaryData(region: GeoRegionItem): GeoJsonObject | null {
  if (!region.boundary_geojson) {
    return null;
  }
  try {
    return JSON.parse(region.boundary_geojson) as GeoJsonObject;
  } catch {
    return null;
  }
}

function regionLevelLabel(level: GeoRegionLevel) {
  if (level === "province") {
    return "Province";
  }
  if (level === "regency") {
    return "Regency/City";
  }
  if (level === "district") {
    return "District";
  }
  return "Village";
}

export default function GeoIntelligenceMap({
  regions,
  points,
  level,
  loading = false,
  pointsLoading = false,
  pointsError = null,
  selectedRegionCode = null,
  onViewportChange,
  onRegionSelect,
}: GeoIntelligenceMapProps) {
  const [zoom, setZoom] = useState(5);
  const visibleRegions = regions.filter((region) => region.latitude !== null && region.longitude !== null);
  const boundaryRegions = useMemo(
    () =>
      regions
        .map((region) => ({ region, boundary: regionBoundaryData(region) }))
        .filter((item): item is { region: GeoRegionItem; boundary: GeoJsonObject } => item.boundary !== null),
    [regions],
  );
  const maxRegionContent = Math.max(1, ...regions.map((region) => region.content_count));
  const showDetailPoints = zoom >= DETAIL_ZOOM_THRESHOLD;
  const visiblePoints = showDetailPoints ? points : [];
  const mapStatus = pointsError
    ? pointsError
    : pointsLoading
      ? "Memuat titik detail..."
      : boundaryRegions.length === 0 && visibleRegions.length === 0 && points.length === 0
        ? "Belum ada koordinat geo yang bisa ditampilkan."
        : showDetailPoints && visiblePoints.length === 0
        ? "Tidak ada titik detail pada area ini."
        : null;

  return (
    <Card
      className="panel-card geo-map-card"
      title={
        <span>
          Indonesia Map <Tag style={{ marginLeft: 8 }}>{regionLevelLabel(level)}</Tag>
        </span>
      }
      loading={loading}
    >
      <MapContainer
        center={[-2.5489, 118.0149]}
        zoom={5}
        minZoom={4}
        maxZoom={13}
        scrollWheelZoom
        className="geo-intelligence-map"
      >
        <TileLayer attribution={LEAFLET_TILE_ATTRIBUTION} url={LEAFLET_TILE_URL} />
        <ViewportTracker onViewportChange={onViewportChange} onZoomChange={setZoom} />

        {boundaryRegions.map(({ region, boundary }) => (
          <GeoJSON
            key={`boundary-${level}-${region.region_code}-${region.content_count}`}
            data={boundary}
            eventHandlers={{
              click: () => onRegionSelect?.(region),
            }}
            style={{
              color: region.region_code === selectedRegionCode ? "#dc2626" : "#0f766e",
              fillColor: region.region_code === selectedRegionCode ? "#fb923c" : "#14b8a6",
              fillOpacity: region.region_code === selectedRegionCode
                ? 0.66
                : regionFillOpacity(region.content_count, maxRegionContent),
              opacity: region.region_code === selectedRegionCode ? 0.92 : 0.72,
              weight: region.region_code === selectedRegionCode ? 2.4 : 1,
            }}
          >
            <Tooltip sticky opacity={0.95}>
              <strong>{region.region_name}</strong>
              <br />
              {region.content_count.toLocaleString("id-ID")} content
              <br />
              {region.issue_count.toLocaleString("id-ID")} issue
              {region.ambiguous_count ? (
                <>
                  <br />
                  {region.ambiguous_count.toLocaleString("id-ID")} ambiguous admin
                </>
              ) : null}
              <br />
              <Text type="secondary">View Content</Text>
            </Tooltip>
          </GeoJSON>
        ))}

        {visibleRegions.map((region) => (
          <CircleMarker
            key={`${level}-${region.region_code}`}
            center={[region.latitude as number, region.longitude as number]}
            radius={regionRadius(region.content_count)}
            eventHandlers={{
              click: () => onRegionSelect?.(region),
            }}
            pathOptions={{
              color: region.region_code === selectedRegionCode ? "#dc2626" : "#2563eb",
              fillColor: region.region_code === selectedRegionCode ? "#fb923c" : "#3b82f6",
              fillOpacity: region.region_code === selectedRegionCode ? 0.68 : 0.32,
              opacity: region.region_code === selectedRegionCode ? 0.96 : 0.74,
              weight: region.region_code === selectedRegionCode ? 2.4 : 1.5,
            }}
          >
            <Tooltip direction="top" offset={[0, -4]} opacity={0.95}>
              <strong>{region.region_name}</strong>
              <br />
              {region.content_count.toLocaleString("id-ID")} content
              <br />
              {region.issue_count.toLocaleString("id-ID")} issue
              <br />
              <Text type="secondary">View Content</Text>
            </Tooltip>
          </CircleMarker>
        ))}

        {visiblePoints.map((point) => (
          <CircleMarker
            key={`point-${point.social_content_id}`}
            center={[point.latitude, point.longitude]}
            radius={pointRadius(point)}
            pathOptions={{
              color: point.status === "MATCHED" ? "#047857" : "#b45309",
              fillColor: point.status === "MATCHED" ? "#10b981" : "#f59e0b",
              fillOpacity: 0.72,
              opacity: 0.9,
              weight: 1,
            }}
          >
            <Popup>
              <div className="geo-map-popup">
                <Text strong>{point.canonical_name || "Geo content"}</Text>
                <div>
                  <Tag color={point.status === "MATCHED" ? "success" : "warning"}>{point.status}</Tag>
                  {point.map_resolution ? <Tag>{point.map_resolution}</Tag> : null}
                  {point.coordinate_accuracy ? <Tag>{point.coordinate_accuracy}</Tag> : null}
                </div>
                <Text type="secondary">
                  {[point.regency, point.province].filter(Boolean).join(", ") || "-"}
                </Text>
              </div>
            </Popup>
          </CircleMarker>
        ))}
        {mapStatus ? <div className="geo-map-status-bar">{mapStatus}</div> : null}
      </MapContainer>
    </Card>
  );
}
