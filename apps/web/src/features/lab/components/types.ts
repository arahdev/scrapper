import type { ExtractionMode } from "../../../lib/api";

export type Candidate = {
  selector?: string;
  row_count?: number;
  area?: number;
  score?: number;
  sample_texts?: string[];
};

export type PreviewPayload = {
  url?: string;
  title?: string;
  candidate_count?: number;
  active_index?: number;
  active_candidate?: Candidate | null;
  columns?: string[];
  column_paths?: string[];
  rows?: string[][];
  raw_rows?: Array<Record<string, string>>;
  extracted_row_count?: number;
  message?: string;
  scroll?: Record<string, unknown> | null;
  extraction_mode?: ExtractionMode;
  source_row_count?: number;
  next_button_selector?: string;
  headless?: boolean;
};

export type NextButtonResult = {
  items?: Array<{ selector?: string; text?: string }>;
  selected?: string;
};
