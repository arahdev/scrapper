import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import {
  getGeoIntelligencePoints,
  getGeoIntelligenceRegions,
  getGeoIntelligenceSummary,
} from "../../../lib/api";
import type {
  GeoIntelligenceSummary,
  GeoPointsResponse,
  GeoRegionsResponse,
  SocialPlatform,
} from "../../../lib/api";
import GeoIntelligencePage from "./GeoIntelligencePage";

vi.mock("../../../lib/api", () => ({
  getGeoIntelligenceSummary: vi.fn(),
  getGeoIntelligenceRegions: vi.fn(),
  getGeoIntelligencePoints: vi.fn(),
}));

vi.mock("../components/GeoIntelligenceMap", () => ({
  default: ({
    regions,
    points,
    loading,
    pointsLoading,
    pointsError,
    onViewportChange,
  }: {
    regions: unknown[];
    points: unknown[];
    loading?: boolean;
    pointsLoading?: boolean;
    pointsError?: string | null;
    onViewportChange?: (viewport: {
      north: number;
      south: number;
      east: number;
      west: number;
      zoom: number;
      canShowDetails: boolean;
    }) => void;
  }) => (
    <section
      data-loading={String(Boolean(loading))}
      data-points={points.length}
      data-points-error={pointsError || ""}
      data-points-loading={String(Boolean(pointsLoading))}
      data-regions={regions.length}
      data-testid="geo-map"
    >
      <button
        type="button"
        onClick={() =>
          onViewportChange?.({
            north: -5,
            south: -7,
            east: 107,
            west: 105,
            zoom: 8,
            canShowDetails: true,
          })
        }
      >
        emit viewport
      </button>
      {regions.length === 0 ? <span>empty regions</span> : null}
    </section>
  ),
  DETAIL_ZOOM_THRESHOLD: 7,
}));

const platforms: SocialPlatform[] = [
  {
    name: "instagram",
    display_name: "Instagram",
    platform_code: "IG",
    base_url: "https://instagram.com",
    worker_url: "http://worker",
    is_active: true,
    created_at: "2026-08-01T00:00:00Z",
    updated_at: "2026-08-01T00:00:00Z",
  },
];

const summaryResponse: GeoIntelligenceSummary = {
  filters: {
    start_date: null,
    end_date: null,
    platform: "instagram",
    primary_topic: null,
    subtopic: null,
    issue_id: null,
  },
  total_geocoded_content: 10,
  matched: 7,
  partial_match: 3,
  ambiguous: 0,
  top_province: {
    region_code: "32",
    region_name: "Jawa Barat",
    parent_code: null,
    content_count: 6,
    issue_count: 2,
    matched_count: 5,
    partial_match_count: 1,
    ambiguous_count: 0,
    latitude: -6.9,
    longitude: 107.6,
    boundary_geojson: '{"type":"Polygon","coordinates":[]}',
  },
  top_regency: null,
};

const regionsResponse: GeoRegionsResponse = {
  filters: summaryResponse.filters,
  level: "province",
  items: [
    {
      region_code: "32",
      region_name: "Jawa Barat",
      parent_code: null,
      content_count: 6,
      issue_count: 2,
      matched_count: 5,
      partial_match_count: 1,
      ambiguous_count: 0,
      latitude: -6.9,
      longitude: 107.6,
      boundary_geojson: '{"type":"Polygon","coordinates":[]}',
    },
  ],
};

const pointsResponse: GeoPointsResponse = {
  filters: summaryResponse.filters,
  limit: 500,
  items: [
    {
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
    },
  ],
};

function mockSuccessfulResponses() {
  vi.mocked(getGeoIntelligenceSummary).mockResolvedValue(summaryResponse);
  vi.mocked(getGeoIntelligenceRegions).mockResolvedValue(regionsResponse);
  vi.mocked(getGeoIntelligencePoints).mockResolvedValue(pointsResponse);
}

describe("GeoIntelligencePage", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockSuccessfulResponses();
  });

  it("renders the page and loads summary and regions without loading global points", async () => {
    render(<GeoIntelligencePage activePlatform="instagram" platforms={platforms} />);

    expect(screen.getByRole("heading", { name: "Geo Intelligence" })).toBeInTheDocument();
    await waitFor(() => {
      expect(getGeoIntelligenceSummary).toHaveBeenCalledWith({ platform: "instagram" });
      expect(getGeoIntelligenceRegions).toHaveBeenCalledWith({
        platform: "instagram",
        level: "province",
        limit: 50,
      });
    });
    expect(getGeoIntelligencePoints).not.toHaveBeenCalled();
  });

  it("shows the loading state while summary and region data are pending", async () => {
    const unresolvedSummary = new Promise<GeoIntelligenceSummary>(() => undefined);
    vi.mocked(getGeoIntelligenceSummary).mockReturnValue(unresolvedSummary);
    vi.mocked(getGeoIntelligenceRegions).mockResolvedValue(regionsResponse);

    render(<GeoIntelligencePage activePlatform="instagram" platforms={platforms} />);

    await waitFor(() => expect(screen.getByTestId("geo-map")).toHaveAttribute("data-loading", "true"));
  });

  it("shows the error state when summary or region loading fails", async () => {
    vi.mocked(getGeoIntelligenceSummary).mockRejectedValue(new Error("Gagal memuat ringkasan."));

    render(<GeoIntelligencePage activePlatform="instagram" platforms={platforms} />);

    expect(await screen.findByText("Gagal memuat ringkasan.")).toBeInTheDocument();
  });

  it("submits filters through the existing geo intelligence API client", async () => {
    render(<GeoIntelligencePage activePlatform="instagram" platforms={platforms} />);

    await waitFor(() => expect(getGeoIntelligenceSummary).toHaveBeenCalledTimes(1));
    vi.mocked(getGeoIntelligenceSummary).mockClear();
    vi.mocked(getGeoIntelligenceRegions).mockClear();

    fireEvent.change(screen.getByPlaceholderText("Primary topic"), {
      target: { value: "Bencana" },
    });
    fireEvent.click(screen.getByRole("button", { name: /filter/i }));

    await waitFor(() => {
      expect(getGeoIntelligenceSummary).toHaveBeenCalledWith(
        expect.objectContaining({
          platform: "instagram",
          primary_topic: "Bencana",
        }),
      );
      expect(getGeoIntelligenceRegions).toHaveBeenCalledWith(
        expect.objectContaining({
          platform: "instagram",
          primary_topic: "Bencana",
          level: "province",
          limit: 50,
        }),
      );
    });
  });

  it("loads detail points with viewport bounds after the map reaches detail zoom", async () => {
    render(<GeoIntelligencePage activePlatform="instagram" platforms={platforms} />);

    await waitFor(() => expect(getGeoIntelligenceSummary).toHaveBeenCalledTimes(1));
    fireEvent.click(screen.getByRole("button", { name: "emit viewport" }));

    await waitFor(() => {
      expect(getGeoIntelligencePoints).toHaveBeenCalledWith({
        platform: "instagram",
        limit: 500,
        north: -5,
        south: -7,
        east: 107,
        west: 105,
      });
    });
    await waitFor(() => expect(screen.getByTestId("geo-map")).toHaveAttribute("data-points", "1"));
  });
});
