import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { ApiError } from "../../api/client";
import { usePermissions } from "../../app/usePermissions";
import { Badge } from "../../components/Badge";
import { Button } from "../../components/Button";
import { Drawer } from "../../components/Drawer";
import { SourceBadge } from "../../components/SourceBadge";
import { useToast } from "../../components/Toast";
import { ReviewActions } from "../review/ReviewActions";
import { SeverityControl } from "./SeverityControl";
import { SuggestionPanel } from "./SuggestionPanel";
import {
  CATEGORY_ICONS,
  highlight,
  useAnswerClarification,
  useFinding,
  type Clarification,
  type Finding,
  type FindingRequirement,
} from "./api";

export interface FindingDrawerProps {
  projectId: string;
  findingId: string | null;
  onClose: () => void;
}

function Source({ requirement }: { requirement: FindingRequirement }) {
  const { workspaceId, projectId } = useParams();
  if (requirement.origin === "post" && requirement.origin_message_id) {
    return <span className="muted">From a post in a channel</span>;
  }
  const where = [requirement.section_heading, requirement.location].filter(Boolean).join(" · ");
  return (
    <span className="muted">
      {where || "From an uploaded document"}
      {requirement.document_id && workspaceId && projectId && (
        <>
          {" · "}
          <Link to={`/w/${workspaceId}/p/${projectId}/requirements`}>Requirements</Link>
        </>
      )}
    </span>
  );
}

function RequirementPanel({ finding, requirement }: { finding: Finding; requirement: FindingRequirement }) {
  const spans = finding.evidence_spans.filter((span) => span.requirement_id === requirement.id);
  return (
    <section className="finding-side" aria-label={requirement.label ?? "Requirement"}>
      <h3 className="mono">
        {requirement.label ?? "Unnumbered"}{" "}
        {requirement.is_protected && (
          <Badge tone="neutral" icon="⚑">
            Protected
          </Badge>
        )}
      </h3>
      <p className="finding-text">
        {highlight(requirement.body, spans).map((part, index) =>
          part.marked ? <mark key={index}>{part.text}</mark> : <span key={index}>{part.text}</span>,
        )}
      </p>
      <Source requirement={requirement} />
    </section>
  );
}

/** The finding's clarification question (US-09) and, until someone answers it, the answer form
 *  (FR-23). An answered question shows the resolution instead. */
function ClarificationPanel({ projectId, finding, clarification }: { projectId: string; finding: Finding; clarification: Clarification }) {
  const { can } = usePermissions({ projectId });
  const notify = useToast();
  const answer = useAnswerClarification(projectId, finding.id);
  const [resolution, setResolution] = useState("");
  return (
    <section aria-label="Clarification">
      <h3>Clarification question</h3>
      <p>
        {clarification.question} <Badge tone="ai">AI</Badge>
      </p>
      {clarification.answered ? (
        <p>
          <strong>Answer:</strong> {clarification.resolution}
        </p>
      ) : (
        can("req.comment") && (
          <form
            className="form-stack"
            onSubmit={(event) => {
              event.preventDefault();
              answer.mutate(
                { clarificationId: clarification.id, resolution: resolution.trim() },
                {
                  onSuccess: () => {
                    setResolution("");
                    notify("Answer recorded", "success");
                  },
                  onError: (error) => notify(error instanceof ApiError ? error.message : "Could not save the answer", "error"),
                },
              );
            }}
          >
            <label>
              Answer
              <textarea rows={2} maxLength={2000} required value={resolution} onChange={(e) => setResolution(e.target.value)} />
            </label>
            <div className="row-actions">
              <Button type="submit" size="sm" loading={answer.isPending} disabled={!resolution.trim()}>
                Record answer
              </Button>
            </div>
          </form>
        )
      )}
    </section>
  );
}

/** A finding side by side (US-05, US-07): both requirements with the problem clause highlighted,
 *  the explanation, what is vague or missing, and how sure the analysis is; then its clarification
 *  question (US-09) and the review actions (US-10). */
/** Who produced the finding, from its actual source (NFR-17): a rule or a person's concern is
 *  never presented as model output (review B23). */
function Provenance({ finding }: { finding: Finding }) {
  if (finding.source === "Rule") return <>Found by a rule check of the stated values, without AI.</>;
  if (finding.source === "Person") return <>Raised by a project member.</>;
  return (
    <>
      Produced by AI analysis{finding.context_version ? ` with project context v${finding.context_version}` : ""}
      {finding.prompt_version ? ` · prompts ${finding.prompt_version}` : ""}.
    </>
  );
}

export function FindingDrawer({ projectId, findingId, onClose }: FindingDrawerProps) {
  const finding = useFinding(findingId);
  const data = finding.data;
  return (
    <Drawer open={findingId !== null} title={data ? `${data.category} finding` : "Finding"} onClose={onClose}>
      {finding.isLoading && <p className="muted">Loading…</p>}
      {finding.isError && <p role="alert">This finding could not be loaded.</p>}
      {data && (
        <>
          <p>
            <Badge tone={data.category === "Conflicting" ? "conflict" : "proposed"} icon={CATEGORY_ICONS[data.category]}>
              {data.category}
            </Badge>{" "}
            {data.source === "AI" && <strong>{data.confidence_percent}% confidence</strong>} <SourceBadge source={data.source} />
          </p>
          <SeverityControl projectId={projectId} finding={data} />
          {data.source === "AI" && data.low_confidence && (
            <p className="low-confidence" role="note">
              <span aria-hidden="true">⚠ </span>Low confidence — recommend manual review
            </p>
          )}
          {data.requirements.length === 2 ? (
            <div className="finding-sides two">
              <RequirementPanel finding={data} requirement={data.requirements[0]} />
              <span className="finding-link" data-category={data.category} aria-hidden="true" />
              <RequirementPanel finding={data} requirement={data.requirements[1]} />
            </div>
          ) : (
            <div className="finding-sides">
              {data.requirements.map((requirement) => (
                <RequirementPanel key={requirement.id} finding={data} requirement={requirement} />
              ))}
            </div>
          )}
          <h3>Why</h3>
          <p>{data.explanation}</p>
          {data.vague_terms.length > 0 && (
            <p>
              <strong>Vague wording:</strong> {data.vague_terms.map((term) => `“${term}”`).join(", ")}
            </p>
          )}
          {data.missing_information.length > 0 && (
            <>
              <strong>What is missing</strong>
              <ul>
                {data.missing_information.map((item) => (
                  <li key={item}>{item}</li>
                ))}
              </ul>
            </>
          )}
          <p className={data.source === "AI" ? "small finding-provenance" : "muted small"}>
            <Provenance finding={data} /> People decide what to do with it.
          </p>
          {data.clarification && (
            <ClarificationPanel projectId={projectId} finding={data} clarification={data.clarification} />
          )}
          <SuggestionPanel findingId={data.id} />
          <ReviewActions finding={data} projectId={projectId} />
        </>
      )}
    </Drawer>
  );
}
