import { useState } from "react";
import { ApiError } from "../../api/client";
import { usePermissions } from "../../app/usePermissions";
import { Badge } from "../../components/Badge";
import { Button } from "../../components/Button";
import { useToast } from "../../components/Toast";
import { useReviewSection, type SrsDetail, type SrsSection } from "./api";

export interface SectionReviewProps {
  projectId: string;
  srs: SrsDetail;
}

function marker(section: SrsSection): string {
  if (section.locked) return "🔒";
  if (section.status === "accepted") return "✓";
  if (section.status === "generating") return "…";
  return "●";
}

/** Section-by-section review of a draft (Pranshu — US-61, FR-107; interface design §8d): accept,
 *  edit, or regenerate with an instruction. AI text stays labelled until accepted; requirement
 *  sections are locked (they change only through change requests). */
export function SectionReview({ projectId, srs }: SectionReviewProps) {
  const { can } = usePermissions({ projectId });
  const [selected, setSelected] = useState(srs.sections.find((s) => s.status === "pending")?.key ?? srs.sections[0]?.key);
  const section = srs.sections.find((s) => s.key === selected) ?? srs.sections[0];
  return (
    <div className="srs-review">
      <nav aria-label="Sections" className="srs-sections">
        <ol>
          {srs.sections.map((s) => (
            <li key={s.key}>
              <button type="button" className="feed-item" aria-current={s.key === section?.key ? "true" : undefined}
                onClick={() => setSelected(s.key)}>
                <span aria-hidden="true">{marker(s)}</span> {s.title}
                {s.ai_pending && <span className="sr-only"> (AI, not yet accepted)</span>}
                {s.ai_pending && " AI"}
              </button>
            </li>
          ))}
        </ol>
      </nav>
      {section && <SectionEditor key={section.key} srsId={srs.id} section={section} canEdit={can("srs.generate")} />}
    </div>
  );
}

function SectionEditor({ srsId, section, canEdit }: { srsId: string; section: SrsSection; canEdit: boolean }) {
  const review = useReviewSection(srsId);
  const notify = useToast();
  const [editing, setEditing] = useState(false);
  const [body, setBody] = useState(section.body);
  const [instruction, setInstruction] = useState("");
  const act = (action: "accept" | "edit" | "regenerate") =>
    review.mutate(
      { key: section.key, action, body: action === "edit" ? body : undefined, instruction: action === "regenerate" ? instruction : undefined },
      {
        onSuccess: () => {
          setEditing(false);
          setInstruction("");
        },
        onError: (error) => notify(error instanceof ApiError ? error.message : "Could not save it", "error"),
      },
    );
  return (
    <article className="card srs-section" aria-label={section.title}>
      <header className="row-actions">
        <h3>{section.title}</h3>
        {section.ai_pending && <Badge tone="ai">AI</Badge>}
        {section.source === "template" && <Badge tone="neutral">Template</Badge>}
        {section.source === "edited" && <Badge tone="info">Edited</Badge>}
      </header>
      {section.locked && (
        <p className="muted small" title="Inserted verbatim by the system from the baseline">
          🔒 Requirement text is inserted verbatim by the system and cannot be edited here; change a
          requirement through a change request.
        </p>
      )}
      {section.note && <p className="muted small">{section.note}</p>}
      {section.status === "generating" ? (
        <p className="muted">Being written…</p>
      ) : editing ? (
        <label className="field">
          Section text (Markdown)
          <textarea rows={12} value={body} maxLength={20000} onChange={(e) => setBody(e.target.value)} />
        </label>
      ) : (
        <pre className="srs-body">{section.body}</pre>
      )}
      {canEdit && !section.locked && section.status !== "generating" && (
        <div className="row-actions">
          {editing ? (
            <>
              <Button variant="primary" loading={review.isPending} disabled={!body.trim()} onClick={() => act("edit")}>
                Save and accept
              </Button>
              <Button variant="ghost" onClick={() => setEditing(false)}>
                Cancel
              </Button>
            </>
          ) : (
            <>
              {section.status !== "accepted" && (
                <Button variant="primary" loading={review.isPending} onClick={() => act("accept")}>
                  Accept
                </Button>
              )}
              <Button onClick={() => setEditing(true)}>Edit</Button>
              {(section.source === "llm" || section.source === "template") && section.key !== "1.4_references" && (
                <>
                  <label>
                    <span className="sr-only">Instruction for the regeneration</span>
                    <input className="input" placeholder='e.g. "shorter, for the client"' value={instruction}
                      maxLength={500} onChange={(e) => setInstruction(e.target.value)} />
                  </label>
                  <Button loading={review.isPending} onClick={() => act("regenerate")}>
                    Regenerate
                  </Button>
                </>
              )}
            </>
          )}
        </div>
      )}
    </article>
  );
}
