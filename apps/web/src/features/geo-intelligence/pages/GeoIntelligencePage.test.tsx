import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import {
  getGeoIntelligenceContents,
  getGeoIntelligencePoints,
  getGeoIntelligenceRegions,
  getGeoIntelligenceSummary,
} from "../../../lib/api";
import type {
  GeoContentsResponse,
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
  getGeoIntelligenceContents: vi.fn(),
}));

vi.mock("../components/GeoIntelligenceMap", () => ({
  default: ({
    regions,
    points,
    loading,
    pointsLoading,
    pointsError,
    onRegionSelect,
    onViewportChange,
  }: {
    regions: Array<{ region_code: string; region_name: string }>;
    points: unknown[];
    loading?: boolean;
    pointsLoading?: boolean;
    pointsError?: string | null;
    onRegionSelect?: (region: { region_code: string; region_name: string }) => void;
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
      {regions.map((region) => (
        <button
          key={region.region_code}
          type="button"
          onClick={() => onRegionSelect?.(region)}
        >
          select {region.region_name}
        </button>
      ))}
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
  region_count: 2,
  issue_count: 3,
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
    {
      region_code: "33",
      region_name: "Jawa Tengah",
      parent_code: null,
      content_count: 4,
      issue_count: 1,
      matched_count: 2,
      partial_match_count: 1,
      ambiguous_count: 1,
      latitude: -7.1,
      longitude: 110.1,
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

const contentsResponse: GeoContentsResponse = {
  filters: summaryResponse.filters,
  level: "province",
  region_code: "32",
  page: 1,
  page_size: 20,
  total: 1,
  total_items: 1,
  total_pages: 1,
  items: [
    {
      id: 1001,
      platform: "instagram",
      author_username: "lombok.update",
      caption: "Banjir menggenangi jalan utama Lombok Tengah.",
      published_at: "2026-08-23T05:30:00Z",
      should_enrich: true,
      skip_reason: null,
      primary_topic: "ENVIRONMENT_DISASTER",
      subtopic: "FLOOD",
      main_entity: "Sungai",
      main_event: "Banjir",
      location: "Lombok Tengah",
      event_date: "2026-08-23",
      enrichment_status: "DONE",
      issue_id: 42,
      issue_name: "Banjir Lombok",
      issue_scope: "REGIONAL",
      issue_status: "ACTIVE",
      issue_assignment_status: "ASSIGNED",
      content_url: "https://instagram.com/p/abc",
      content_type: "image",
      media_type: "photo",
      media_url: "https://cdn.example.test/abc.jpg",
      like_count: 120,
      comment_count: 8,
      share_count: 3,
      view_count: 500,
      repost_count: 1,
      geo_status: "PARTIAL_MATCH",
    },
  ],
};

const emptyContentsResponse: GeoContentsResponse = {
  ...contentsResponse,
  items: [],
  total: 0,
  total_items: 0,
  total_pages: 0,
};

function dateRange(days: number) {
  const end = new Date();
  end.setHours(0, 0, 0, 0);
  const start = new Date(end);
  start.setDate(end.getDate() - (days - 1));
  const toInputDate = (value: Date) =>
    `${value.getFullYear()}-${String(value.getMonth() + 1).padStart(2, "0")}-${String(
      value.getDate(),
    ).padStart(2, "0")}`;
  return {
    start_date: toInputDate(start),
    end_date: toInputDate(end),
  };
}

function mockSuccessfulResponses() {
  vi.mocked(getGeoIntelligenceSummary).mockResolvedValue(summaryResponse);
  vi.mocked(getGeoIntelligenceRegions).mockResolvedValue(regionsResponse);
  vi.mocked(getGeoIntelligencePoints).mockResolvedValue(pointsResponse);
  vi.mocked(getGeoIntelligenceContents).mockResolvedValue(contentsResponse);
}

describe("GeoIntelligencePage", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockSuccessfulResponses();
  });

  it("renders the page and loads summary and regions without loading global points", async () => {
    const range = dateRange(7);

    render(<GeoIntelligencePage activePlatform="instagram" platforms={platforms} />);

    expect(screen.getByRole("heading", { name: "Geo Intelligence" })).toBeInTheDocument();
    await waitFor(() => {
      expect(getGeoIntelligenceSummary).toHaveBeenCalledWith(
        expect.objectContaining({
          platform: "instagram",
          ...range,
        }),
      );
      expect(getGeoIntelligenceRegions).toHaveBeenCalledWith(
        expect.objectContaining({
          platform: "instagram",
          ...range,
          level: "province",
          limit: 50,
        }),
      );
    });
    expect(getGeoIntelligencePoints).not.toHaveBeenCalled();
    expect(getGeoIntelligenceContents).not.toHaveBeenCalled();
  });

  it("applies Today and 30 Days quick date filters immediately", async () => {
    render(<GeoIntelligencePage activePlatform="instagram" platforms={platforms} />);

    await waitFor(() => expect(getGeoIntelligenceSummary).toHaveBeenCalledTimes(1));
    vi.mocked(getGeoIntelligenceSummary).mockClear();
    vi.mocked(getGeoIntelligenceRegions).mockClear();

    fireEvent.click(screen.getByText("Today"));
    await waitFor(() => {
      expect(getGeoIntelligenceSummary).toHaveBeenCalledWith(
        expect.objectContaining({
          platform: "instagram",
          ...dateRange(1),
        }),
      );
      expect(getGeoIntelligenceRegions).toHaveBeenCalledWith(
        expect.objectContaining({
          platform: "instagram",
          ...dateRange(1),
        }),
      );
    });

    vi.mocked(getGeoIntelligenceSummary).mockClear();
    vi.mocked(getGeoIntelligenceRegions).mockClear();

    fireEvent.click(screen.getByText("30 Days"));
    await waitFor(() => {
      expect(getGeoIntelligenceSummary).toHaveBeenCalledWith(
        expect.objectContaining({
          platform: "instagram",
          ...dateRange(30),
        }),
      );
    });
  });

  it("switches to Custom when the date range is edited manually", async () => {
    render(<GeoIntelligencePage activePlatform="instagram" platforms={platforms} />);

    await waitFor(() => expect(getGeoIntelligenceSummary).toHaveBeenCalledTimes(1));
    vi.mocked(getGeoIntelligenceSummary).mockClear();
    vi.mocked(getGeoIntelligenceRegions).mockClear();

    fireEvent.change(screen.getByLabelText("Start date"), {
      target: { value: "2026-08-01" },
    });
    fireEvent.change(screen.getByLabelText("End date"), {
      target: { value: "2026-08-10" },
    });
    fireEvent.click(screen.getByRole("button", { name: /filter/i }));

    await waitFor(() => {
      expect(getGeoIntelligenceSummary).toHaveBeenCalledWith(
        expect.objectContaining({
          platform: "instagram",
          start_date: "2026-08-01",
          end_date: "2026-08-10",
        }),
      );
    });
    expect(screen.getByText("Custom")).toBeInTheDocument();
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
    const range = dateRange(7);

    render(<GeoIntelligencePage activePlatform="instagram" platforms={platforms} />);

    await waitFor(() => expect(getGeoIntelligenceSummary).toHaveBeenCalledTimes(1));
    fireEvent.click(screen.getByRole("button", { name: "emit viewport" }));

    await waitFor(() => {
      expect(getGeoIntelligencePoints).toHaveBeenCalledWith(
        expect.objectContaining({
          platform: "instagram",
          ...range,
          limit: 500,
          north: -5,
          south: -7,
          east: 107,
          west: 105,
        }),
      );
    });
    await waitFor(() => expect(screen.getByTestId("geo-map")).toHaveAttribute("data-points", "1"));
  });

  it("opens the region drawer after a region is selected from the map", async () => {
    const range = dateRange(7);

    render(<GeoIntelligencePage activePlatform="instagram" platforms={platforms} />);

    fireEvent.click(await screen.findByRole("button", { name: "select Jawa Barat" }));

    await waitFor(() => {
      expect(getGeoIntelligenceContents).toHaveBeenCalledWith(
        expect.objectContaining({
          platform: "instagram",
          ...range,
          level: "province",
          region_code: "32",
          page: 1,
          page_size: 20,
        }),
      );
    });
    expect(await screen.findByText("Banjir menggenangi jalan utama Lombok Tengah.")).toBeInTheDocument();
    expect(screen.getByText(/Banjir Lombok/)).toBeInTheDocument();
  });

  it("updates drawer contents when another region is selected", async () => {
    render(<GeoIntelligencePage activePlatform="instagram" platforms={platforms} />);

    fireEvent.click(await screen.findByRole("button", { name: "select Jawa Barat" }));
    await waitFor(() => expect(getGeoIntelligenceContents).toHaveBeenCalledTimes(1));

    fireEvent.click(screen.getByRole("button", { name: "select Jawa Tengah" }));

    await waitFor(() => {
      expect(getGeoIntelligenceContents).toHaveBeenLastCalledWith(
        expect.objectContaining({
          level: "province",
          region_code: "33",
          page: 1,
          page_size: 20,
        }),
      );
    });
  }, 15000);

  it("loads region drawer contents with the active page filters", async () => {
    render(<GeoIntelligencePage activePlatform="instagram" platforms={platforms} />);

    await waitFor(() => expect(getGeoIntelligenceSummary).toHaveBeenCalledTimes(1));
    fireEvent.change(screen.getByPlaceholderText("Primary topic"), {
      target: { value: "ENVIRONMENT_DISASTER" },
    });
    fireEvent.click(screen.getByRole("button", { name: /filter/i }));
    await waitFor(() =>
      expect(getGeoIntelligenceSummary).toHaveBeenCalledWith(
        expect.objectContaining({
          primary_topic: "ENVIRONMENT_DISASTER",
        }),
      ),
    );

    fireEvent.click(await screen.findByRole("button", { name: "select Jawa Barat" }));

    await waitFor(() => {
      expect(getGeoIntelligenceContents).toHaveBeenCalledWith(
        expect.objectContaining({
          primary_topic: "ENVIRONMENT_DISASTER",
          level: "province",
          region_code: "32",
        }),
      );
    });
  });

  it("shows loading, empty, and error states in the region drawer", async () => {
    const unresolvedContents = new Promise<GeoContentsResponse>(() => undefined);
    vi.mocked(getGeoIntelligenceContents).mockReturnValueOnce(unresolvedContents);

    const { unmount } = render(<GeoIntelligencePage activePlatform="instagram" platforms={platforms} />);

    fireEvent.click(await screen.findByRole("button", { name: "select Jawa Barat" }));
    expect(await screen.findByTestId("region-content-loading")).toBeInTheDocument();
    unmount();

    vi.clearAllMocks();
    mockSuccessfulResponses();
    vi.mocked(getGeoIntelligenceContents).mockResolvedValue(emptyContentsResponse);
    const emptyRender = render(<GeoIntelligencePage activePlatform="instagram" platforms={platforms} />);
    fireEvent.click(await screen.findByRole("button", { name: "select Jawa Barat" }));
    expect(
      await screen.findByText("No content found for this region in the selected period."),
    ).toBeInTheDocument();
    emptyRender.unmount();

    vi.clearAllMocks();
    mockSuccessfulResponses();
    vi.mocked(getGeoIntelligenceContents).mockRejectedValue(new Error("Gagal memuat konten region."));
    render(<GeoIntelligencePage activePlatform="instagram" platforms={platforms} />);
    fireEvent.click(await screen.findByRole("button", { name: "select Jawa Barat" }));
    expect(await screen.findByText("Gagal memuat konten region.")).toBeInTheDocument();
  }, 15000);

  it("opens the existing content URL when a drawer content item is clicked", async () => {
    const openSpy = vi.spyOn(window, "open").mockImplementation(() => null);

    render(<GeoIntelligencePage activePlatform="instagram" platforms={platforms} />);

    fireEvent.click(await screen.findByRole("button", { name: "select Jawa Barat" }));
    const openPostButtons = await screen.findAllByRole("button", { name: /open post/i });
    fireEvent.click(openPostButtons[0]);

    expect(openSpy).toHaveBeenCalledWith("https://instagram.com/p/abc", "_blank", "noreferrer");
    openSpy.mockRestore();
  }, 15000);
});
