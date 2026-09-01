import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import type React from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import type { GeoPointItem, GeoRegionItem } from "../../../lib/api";
import GeoIntelligenceMap from "./GeoIntelligenceMap";

const leafletMock = vi.hoisted(() => {
  const handlers: Record<string, () => void> = {};
  const fakeMap = {
    fitBounds: vi.fn(),
    flyTo: vi.fn(),
    getBounds: vi.fn(() => ({
      getNorth: () => -5,
      getSouth: () => -7,
      getEast: () => 107,
      getWest: () => 105,
    })),
    getZoom: vi.fn(() => 8),
  };
  return { fakeMap, handlers };
});

vi.mock("react-leaflet", () => ({
  MapContainer: ({ children }: { children: React.ReactNode }) => (
    <div data-testid="leaflet-map">{children}</div>
  ),
  TileLayer: () => <div data-testid="tile-layer" />,
  CircleMarker: ({
    children,
    center,
    eventHandlers,
  }: {
    children: React.ReactNode;
    center: [number, number];
    eventHandlers?: { click?: () => void };
  }) => (
    <div data-center={JSON.stringify(center)} data-testid="circle-marker" onClick={eventHandlers?.click}>
      {children}
    </div>
  ),
  GeoJSON: ({
    children,
    eventHandlers,
  }: {
    children: React.ReactNode;
    eventHandlers?: { click?: () => void };
  }) => (
    <div data-testid="geojson-boundary" onClick={eventHandlers?.click}>
      {children}
    </div>
  ),
  Popup: ({ children }: { children: React.ReactNode }) => <div data-testid="popup">{children}</div>,
  Tooltip: ({ children }: { children: React.ReactNode }) => <div data-testid="tooltip">{children}</div>,
  useMap: () => leafletMock.fakeMap,
  useMapEvents: (handlers: Record<string, () => void>) => {
    leafletMock.handlers.moveend = handlers.moveend;
    leafletMock.handlers.zoomend = handlers.zoomend;
    return leafletMock.fakeMap;
  },
}));

const region: GeoRegionItem = {
  region_code: "32",
  region_name: "Jawa Barat",
  parent_code: null,
  content_count: 9,
  issue_count: 2,
  matched_count: 7,
  partial_match_count: 1,
  ambiguous_count: 1,
  latitude: -6.9,
  longitude: 107.6,
  boundary_geojson: '{"type":"Polygon","coordinates":[]}',
};

const point: GeoPointItem = {
  social_content_id: 1001,
  canonical_name: "Monas",
  latitude: -6.1754,
  longitude: 106.8272,
  map_resolution: "POI",
  coordinate_accuracy: "EXACT",
  status: "MATCHED",
  province: "DKI Jakarta",
  regency: "Jakarta Pusat",
  primary_topic: "Politik",
  subtopic: null,
};

describe("GeoIntelligenceMap", () => {
  beforeEach(() => {
    leafletMock.fakeMap.fitBounds.mockClear();
    leafletMock.fakeMap.flyTo.mockClear();
    leafletMock.fakeMap.getZoom.mockReturnValue(8);
  });

  it("renders region bubbles and detail points", async () => {
    const onViewportChange = vi.fn();

    render(
      <GeoIntelligenceMap
        regions={[region]}
        points={[point]}
        level="province"
        onViewportChange={onViewportChange}
      />,
    );

    await waitFor(() => {
      expect(onViewportChange).toHaveBeenCalledWith(
        expect.objectContaining({
          north: -5,
          south: -7,
          east: 107,
          west: 105,
          zoom: 8,
          canShowDetails: true,
        }),
      );
    });
    await waitFor(() => expect(screen.getAllByTestId("circle-marker")).toHaveLength(2));
    expect(screen.getByTestId("geojson-boundary")).toBeInTheDocument();
    expect(screen.getAllByText("Jawa Barat").length).toBeGreaterThan(0);
    expect(screen.getByText("Monas")).toBeInTheDocument();
  });

  it("shows an empty map state when no region or point can be rendered", () => {
    leafletMock.fakeMap.getZoom.mockReturnValue(5);

    render(<GeoIntelligenceMap regions={[]} points={[]} level="province" />);

    expect(screen.getByTestId("leaflet-map")).toBeInTheDocument();
    expect(screen.getByText("Belum ada koordinat geo yang bisa ditampilkan.")).toBeInTheDocument();
  });

  it("shows point loading and error states inside the map", () => {
    const { rerender } = render(
      <GeoIntelligenceMap regions={[region]} points={[]} level="province" pointsLoading />,
    );

    expect(screen.getByText("Memuat titik lokasi content...")).toBeInTheDocument();

    rerender(
      <GeoIntelligenceMap
        regions={[region]}
        points={[]}
        level="province"
        pointsError="Gagal mengambil titik geo intelligence."
      />,
    );

    expect(screen.getByText("Gagal mengambil titik geo intelligence.")).toBeInTheDocument();
  });

  it("moves the viewport to the selected focus region", async () => {
    render(
      <GeoIntelligenceMap
        focusRegion={{ ...region, boundary_geojson: null }}
        focusRegionLevel="regency"
        regions={[region]}
        points={[]}
        level="district"
      />,
    );

    await waitFor(() => {
      expect(leafletMock.fakeMap.flyTo).toHaveBeenCalledWith([-6.9, 107.6], 10, { duration: 0.8 });
    });
  });

  it("notifies selected regions from boundary and bubble clicks", () => {
    const onRegionSelect = vi.fn();

    render(
      <GeoIntelligenceMap
        regions={[region]}
        points={[]}
        level="province"
        selectedRegionCode="32"
        onRegionSelect={onRegionSelect}
      />,
    );

    fireEvent.click(screen.getByTestId("geojson-boundary"));
    fireEvent.click(screen.getByTestId("circle-marker"));

    expect(onRegionSelect).toHaveBeenCalledTimes(2);
    expect(onRegionSelect).toHaveBeenCalledWith(region);
  });
});
