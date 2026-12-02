// explicit extension: the check script loads this module through Node's ESM loader
import { isRecord } from "./json.ts";

export const REIMPORT_CONFIRM_TEXT =
  "Re-import all datasets? IMDb publishes full dumps, so this re-downloads every dataset (~30 GB) and takes hours.";

export interface ReimportRequest {
  url: string;
  method: "POST";
  headers: Record<string, string>;
  body: string;
}

export function buildReimportRequest(token: string): ReimportRequest {
  const headers: Record<string, string> = {
    Accept: "application/json",
    "Content-Type": "application/json",
  };
  if (token) {
    headers.Authorization = `Bearer ${token}`;
  }
  return {
    url: "/api/ingest",
    method: "POST",
    headers,
    body: JSON.stringify({ force: true }),
  };
}

export function reimportMessage(status: number, detail: string | null): string {
  if (status === 409) {
    return "An import is already running";
  }
  if (status >= 200 && status < 300) {
    return "Reimport started";
  }
  if (detail) {
    return `Failed to start import: ${detail}`;
  }
  return `Failed to start import (${status})`;
}

export async function readErrorDetail(
  response: Response,
): Promise<string | null> {
  try {
    const body = (await response.json()) as unknown;
    if (isRecord(body) && typeof body.detail === "string") {
      return body.detail;
    }
  } catch {
    return null;
  }
  return null;
}
