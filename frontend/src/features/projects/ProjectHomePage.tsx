import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { ApiError } from "../../api/client";
import { useAuth } from "../../app/auth";
import { useProjectRealtime } from "../../app/socket";
import { usePermissions } from "../../app/usePermissions";
import { Badge } from "../../components/Badge";
import { Button } from "../../components/Button";
import { useToast } from "../../components/Toast";
import { useArchiveDocument, useDocuments, useProject } from "./api";
import { UsagePanel } from "../usage/UsagePanel";
import { DocumentProgressList, UploadDialog } from "./UploadDialog";

/** Project home for Sprint 1: the project, its status, and its documents with live progress.
 *  The dashboard cards of the Home board arrive with US-13 (Sprint 5). */
export function ProjectHomePage() {
  const { workspaceId = "", projectId = "" } = useParams();
  useProjectRealtime(projectId);
  const { user } = useAuth();
  const project = useProject(projectId);
  const documents = useDocuments(projectId);
  const { can } = usePermissions({ projectId });
  const [uploading, setUploading] = useState(false);
  const archive = useArchiveDocument(projectId);
  const toast = useToast();

  if (project.isLoading) return <p className="page">Loading project…</p>;
  if (project.isError) {
    const isNotFound = project.error instanceof ApiError && project.error.status === 404;
    if (isNotFound) {
      return <p className="page">This project does not exist or you have no access.</p>;
    }
    return (
      <div className="page" role="alert">
        <h1>Could not load project</h1>
        <p className="field-error">
          {project.error instanceof Error ? project.error.message : "Failed to load project."}
        </p>
        <Button onClick={() => void project.refetch()}>Try again</Button>
      </div>
    );
  }
  if (!project.data) return <p className="page">This project does not exist or you have no access.</p>;

  return (
    <div className="page">
      <div className="page-header">
        <div>
          <div className="eyebrow">
            {project.data.name} · context v{project.data.context_version}
          </div>
          <h1>Hello, {user?.full_name.split(" ")[0]}</h1>
        </div>
        <div style={{ display: "flex", gap: 8 }}>
          {(can("doc.upload") || can("baseline.manage")) && (
            <Button onClick={() => setUploading(true)}>Upload SRS</Button>
          )}
          <Link className="btn btn-primary" to={`/w/${workspaceId}/p/${projectId}/requirements`}>
            View requirements
          </Link>
        </div>
      </div>

      <section className="card" style={{ padding: 20, marginBottom: 24 }}>
        <h2 style={{ marginTop: 0, fontSize: 18 }}>Status</h2>
        {project.data.status === "active" ? (
          <Badge tone="approved">Active — analysis enabled</Badge>
        ) : (
          <Badge tone="proposed">Setup — analysis waits for the project context</Badge>
        )}
      </section>

      <div style={{ marginBottom: 24 }}>
        <UsagePanel projectId={projectId} />
      </div>

      <section aria-label="Documents">
        <h2 style={{ fontSize: 18 }}>Documents</h2>
        {documents.data && documents.data.items.length === 0 ? (
          <p className="muted">No documents yet.</p>
        ) : (
          <DocumentProgressList
            documents={documents.data?.items ?? []}
            onRemove={
              can("baseline.manage")
                ? (doc) => {
                    if (!window.confirm(`Remove ${doc.filename}? Its requirements and baselines stay; only the file goes.`)) return;
                    archive.mutate(doc.document_id, {
                      onSuccess: () => toast(`${doc.filename} removed.`, "success"),
                      onError: (error) => toast(error instanceof ApiError ? error.message : "It could not be removed.", "error"),
                    });
                  }
                : undefined
            }
          />
        )}
      </section>
      <UploadDialog projectId={projectId} open={uploading} onClose={() => setUploading(false)} />
    </div>
  );
}
