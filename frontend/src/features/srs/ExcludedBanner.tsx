import { useState } from "react";
import { ApiError } from "../../api/client";
import { apiDownload } from "../../api/download";
import { Button } from "../../components/Button";
import { useToast } from "../../components/Toast";
import { useOpenItemsCounts } from "./api";

export interface ExcludedBannerProps {
  /** The open-items route: /baselines/{id}/open-items or /projects/{id}/open-items. */
  openItemsPath: string;
  /** The template export route: /baselines/{id}/export or /projects/{id}/export (US-41). */
  exportPath?: string;
  name: string; // file name stem, e.g. "srs-v1.0"
}

const WORDS: Record<string, [string, string]> = {
  proposed_requirements: ["proposed requirement", "proposed requirements"],
  open_findings: ["open finding", "open findings"],
  open_change_requests: ["open change request", "open change requests"],
  open_issues: ["open issue", "open issues"],
};

/** What an SRS export leaves out, before exporting it (Pranshu — US-59, FR-102, DR-22): the
 *  approved specification and the unresolved items are always separate documents. */
export function ExcludedBanner({ openItemsPath, exportPath, name }: ExcludedBannerProps) {
  const counts = useOpenItemsCounts(openItemsPath);
  const notify = useToast();
  const [busy, setBusy] = useState<string | null>(null);
  const parts = Object.entries(counts.data?.counts ?? {})
    .filter(([, n]) => n > 0)
    .map(([key, n]) => `${n} ${WORDS[key]?.[n === 1 ? 0 : 1] ?? key}`);

  const download = async (path: string, format: string, filename: string) => {
    setBusy(`${path}-${format}`);
    try {
      await apiDownload(path, `${filename}.${format}`, { format });
    } catch (error) {
      notify(error instanceof ApiError ? error.message : "The download failed", "error");
    } finally {
      setBusy(null);
    }
  };

  return (
    <div className="excluded-banner" role="note">
      <p className="small">
        Exports contain only Approved and Implemented requirements.{" "}
        {counts.isLoading
          ? "Counting what is left out…"
          : parts.length
            ? `Not included: ${parts.join(", ")} — they are in the open-items report.`
            : "Nothing is left out."}
      </p>
      <div className="row-actions">
        {exportPath &&
          (["docx", "pdf", "md"] as const).map((format) => (
            <Button key={format} size="sm" loading={busy === `${exportPath}-${format}`}
              onClick={() => void download(exportPath, format, `${name}-template`)}>
              Template {format.toUpperCase()}
            </Button>
          ))}
        {(["pdf", "md"] as const).map((format) => (
          <Button key={format} size="sm" variant="ghost" loading={busy === `${openItemsPath}-${format}`}
            onClick={() => void download(openItemsPath, format, `${name}-open-items`)}>
            Open items {format.toUpperCase()}
          </Button>
        ))}
      </div>
    </div>
  );
}
