"use client";

import { useEffect, useState } from "react";
import { api, downloadReport, errorMessage, type Report } from "@/lib/api";

export function ReportList() {
  const [reports, setReports] = useState<Report[] | null>(null);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api<Report[]>("/reports")
      .then(setReports)
      .catch((cause) => setError(errorMessage(cause)));
  }, []);

  const run = async (report: Report, action: () => Promise<void>) => {
    setBusyId(report.id);
    setError(null);
    try {
      await action();
    } catch (cause) {
      setError(errorMessage(cause));
    } finally {
      setBusyId(null);
    }
  };

  const remove = async (report: Report) => {
    if (!window.confirm(`Delete the report "${report.title}"?`)) {
      return;
    }
    await run(report, async () => {
      await api(`/reports/${report.id}`, "DELETE");
      setReports((items) => items?.filter((item) => item.id !== report.id) ?? null);
    });
  };

  return (
    <section className="mx-auto max-w-3xl">
      <h2 className="text-xl font-semibold text-ink">Reports</h2>
      <p className="mt-2 text-sm text-ink/65">
        A report keeps a chat as it was when you created it, even if you continue or delete the chat.
      </p>
      {error ? (
        <p role="alert" className="mt-3 text-sm text-signal">
          {error}
        </p>
      ) : null}
      {reports?.length === 0 ? (
        <p className="mt-6 text-ink/65">No reports yet. Open a finished chat and choose “Create PDF report”.</p>
      ) : null}
      <ul className="mt-4 grid gap-2">
        {reports?.map((report) => (
          <li
            key={report.id}
            className="flex flex-wrap items-center gap-x-4 gap-y-1 border border-line bg-white px-4 py-3 text-sm"
          >
            <span className="min-w-0 flex-1 truncate font-medium text-ink">{report.title}</span>
            <time dateTime={report.created_at} className="text-ink/60">
              {new Date(report.created_at).toLocaleString()}
            </time>
            <button
              disabled={busyId === report.id}
              aria-label={`Download ${report.title}`}
              className="text-pine underline disabled:opacity-60"
              onClick={() => run(report, () => downloadReport(report))}
            >
              {busyId === report.id ? "Working..." : "Download PDF"}
            </button>
            <button
              disabled={busyId === report.id}
              aria-label={`Delete report ${report.title}`}
              className="text-signal disabled:opacity-60"
              onClick={() => remove(report)}
            >
              Delete
            </button>
          </li>
        ))}
      </ul>
    </section>
  );
}
