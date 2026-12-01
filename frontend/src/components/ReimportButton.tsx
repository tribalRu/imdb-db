import { useState } from "react";

interface ReimportButtonProps {
  token: string;
}

export function ReimportButton({ token }: ReimportButtonProps) {
  const [busy, setBusy] = useState<boolean>(false);
  const [message, setMessage] = useState<string>("");

  async function startReimport(): Promise<void> {
    const confirmed = window.confirm(
      "Re-import all datasets? IMDb publishes full dumps, so this re-downloads every dataset (~30 GB) and takes hours.",
    );
    if (!confirmed) {
      return;
    }

    setBusy(true);
    setMessage("");

    try {
      const headers: HeadersInit = {
        Accept: "application/json",
        "Content-Type": "application/json",
      };
      if (token) {
        headers.Authorization = `Bearer ${token}`;
      }

      const response = await fetch("/api/ingest", {
        method: "POST",
        headers,
        body: JSON.stringify({ force: true }),
      });

      if (response.status === 409) {
        setMessage("An import is already running");
      } else if (!response.ok) {
        setMessage(`Failed to start import (${response.status})`);
      } else {
        setMessage("Reimport started");
      }
    } catch {
      setMessage("Failed to start import");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="flex flex-col items-start gap-1">
      <button
        type="button"
        onClick={() => void startReimport()}
        disabled={busy}
        className="border border-amber-500/60 px-3 py-1 text-xs uppercase tracking-wide text-amber-300 transition hover:bg-amber-500/10 disabled:cursor-not-allowed disabled:opacity-60"
      >
        {busy ? "Starting..." : "Reimport All"}
      </button>
      {message ? (
        <span className="text-[10px] text-zinc-400">{message}</span>
      ) : null}
    </div>
  );
}
