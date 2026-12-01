export type HttpMethod = "GET" | "POST";
export type FieldLocation = "path" | "query" | "body";
export type FieldType = "text" | "number" | "list" | "boolean";
export type FieldValue = string | number | string[] | boolean | undefined;
export type RenderMode = "json" | "rendered";

export interface EndpointField {
  key: string;
  label: string;
  in: FieldLocation;
  type: FieldType;
  required?: boolean;
  defaultValue?: string;
  placeholder?: string;
}

export interface EndpointConfig {
  id: string;
  title: string;
  method: HttpMethod;
  path: string;
  description: string;
  fields: EndpointField[];
}

export type EndpointFormValues = Record<string, string>;
export type FormsState = Record<string, EndpointFormValues>;

export interface EndpointResponse {
  ok: boolean;
  status: number | "client";
  url: string;
  response: unknown;
}

export type ResponsesState = Record<string, EndpointResponse>;
export type LoadingState = Record<string, boolean>;

export interface IngestProgressItem {
  name: string;
  status: string;
  duration?: number;
  error?: string;
}

export interface IngestProgressStageStep {
  id: string;
  label: string;
  status: "queued" | "running" | "completed";
  percent: number;
}

export interface IngestIndexItem {
  name: string;
  status: "queued" | "running" | "completed" | "failed";
  phase?: string | null;
  duration?: number | null;
}

export interface IngestActiveDetail {
  stage: string;
  detail: string;
  bytes_current: number;
  bytes_total: number;
  uncompressed_bytes: number;
  percent: number;
  speed_mb_s: number;
  eta_seconds: number | null;
  substage?: string | null;
  rows_inserted?: number | null;
  rows_updated?: number | null;
  index_total?: number | null;
  index_completed?: number | null;
  index_items?: IngestIndexItem[];
}

export interface IngestProgressData {
  is_running: boolean;
  started_at: number | null;
  finished_at: number | null;
  elapsed_seconds: number;
  total_count: number;
  completed_count: number;
  percent: number;
  active_datasets: string[];
  current_dataset: string | null;
  current_detail: IngestActiveDetail | null;
  stage_steps: IngestProgressStageStep[];
  items: IngestProgressItem[];
}

export interface DatasetStatus {
  dataset_name: string;
  last_updated_at: string | null;
}

export interface StatusResponse {
  last_updated_at: string | null;
  datasets: DatasetStatus[];
}
