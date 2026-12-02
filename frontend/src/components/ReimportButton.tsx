import { useState } from "react";
import {
  buildReimportRequest,
  readErrorDetail,
  REIMPORT_CONFIRM_TEXT,
  reimportMessage,
} from "../lib/reimport";

interface ReimportButtonProps {
  token: string;
}

export function ReimportButton({ token }: ReimportButtonProps) {
  const [busy, setBusy] = useState<boolean>(false);
  const [message, setMessage] = useState<string>("");

  async function startReimport(): Promise<void> {
    const confirmed = window.confirm(REIMPORT_CONFIRM_TEXT);
    if (!confirmed) {
      return;
    }

    setBusy(true);
    setMessage("");

    try {
      const request = buildReimportRequest(token);
      const response = await fetch(request.url, {
        method: request.method,
        headers: request.headers,
        body: request.body,
      });

      const detail = response.ok ? null : await readErrorDetail(response);
      setMessage(reimportMessage(response.status, detail));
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
        <span role="status" className="text-[10px] text-zinc-400">
          {message}
        </span>
      ) : null}
    </div>
  );
}
