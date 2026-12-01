import { useEffect, useState } from "react";
import type { StatusResponse } from "../types/api";

interface DatasetStatusProps {
  token: string;
  refreshKey: number;
}

function formatDate(iso: string): string {
  const parsed = new Date(iso);
  if (Number.isNaN(parsed.getTime())) {
    return iso;
  }
  return parsed.toLocaleString(undefined, {
    year: "numeric",
    month: "short",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function DatasetStatus({ token, refreshKey }: DatasetStatusProps) {
  const [status, setStatus] = useState<StatusResponse | null>(null);
  const [open, setOpen] = useState(false);

  useEffect(() => {
    let cancelled = false;

    async function load() {
      try {
        const headers: HeadersInit = { Accept: "application/json" };
        if (token) {
          headers.Authorization = `Bearer ${token}`;
        }
        const response = await fetch("/api/status", { headers });
        if (!response.ok) {
          return;
        }
        const payload = (await response.json()) as StatusResponse;
        if (!cancelled) {
          setStatus(payload);
        }
      } catch {
        // keep the last known status
      }
    }

    void load();
    return () => {
      cancelled = true;
    };
  }, [token, refreshKey]);

  if (!status) {
    return null;
  }

  const latest = status.last_updated_at;

  return (
    <div className="relative">
      <button
        type="button"
        onClick={() => setOpen((prev) => !prev)}
        aria-expanded={open}
        title={latest ?? "never imported"}
        className="border border-zinc-700 px-3 py-1 text-xs uppercase tracking-wide text-zinc-200 transition hover:border-amber-500 hover:text-amber-300"
      >
        Data updated: {latest ? formatDate(latest) : "never"}
      </button>
      {open ? (
        <div className="absolute right-0 z-30 mt-1 w-72 border border-zinc-700 bg-zinc-950 p-3 text-xs shadow-flat">
          <p className="mb-2 uppercase tracking-wide text-zinc-500">Datasets</p>
          <ul className="flex flex-col gap-1">
            {status.datasets.map((dataset) => (
              <li
                key={dataset.dataset_name}
                className="flex items-baseline justify-between gap-3"
                title={dataset.last_updated_at ?? "never imported"}
              >
                <span className="truncate font-mono text-zinc-300">
                  {dataset.dataset_name}
                </span>
                <span className="shrink-0 text-zinc-400">
                  {dataset.last_updated_at
                    ? formatDate(dataset.last_updated_at)
                    : "never"}
                </span>
              </li>
            ))}
          </ul>
        </div>
      ) : null}
    </div>
  );
}
