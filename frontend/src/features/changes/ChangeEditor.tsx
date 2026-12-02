import { useState } from "react";
import { Link, useLocation, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { ApiError } from "../../api/client";
import { usePermissions } from "../../app/usePermissions";
import { Button } from "../../components/Button";
import { useToast } from "../../components/Toast";
import { WordDiff } from "../../components/WordDiff";
import { useMembers } from "../channels/api";
import { AuthoringPanel } from "../composer/AuthoringPanel";
import { TBD, type Prefill } from "../findings/suggestions";
import { useIssues } from "../issues/api";
import { useRequirements } from "../requirements/api";
import { useRequirement, type RequirementDetail } from "../map/api";
import {
  useImpact,
  useOpenChangeRequest,
  useUpdateChangeRequest,
  type ChangeKind,
  type ChangeRequest,
} from "./api";

/** The change editor for a new request (US-33, interface design §7.1), opened from **Propose
 *  change** on a requirement or an issue: ``changes/new?requirement=<id>&resolves=<ISS number>``. */
export function ChangeEditor() {
  const { projectId = "" } = useParams();
  const [search] = useSearchParams();
  const requirementId = search.get("requirement");
  const requirement = useRequirement(requirementId);
  const { can, isLoading } = usePermissions({ projectId });

  if (!requirementId) {
    return <RequirementPicker projectId={projectId} canOpen={!isLoading && can("rcr.open")} />;
  }
  // Cached data stays on screen through a failed background refresh: the form keeps the draft.
  if (!requirement.data) {
    if (requirement.isLoading || isLoading) return <p className="page muted">Loading the requirement…</p>;
    return <p className="page" role="alert">This requirement could not be loaded.</p>;
  }
  if (isLoading) return <p className="page muted">Loading the requirement…</p>;
  if (requirement.data.project_id !== projectId) {
    // Opened with another project's requirement id: the request (and its ISS numbers) would land
    // in that project, so the editor refuses it here.
    return <p className="page" role="alert">This requirement belongs to another project.</p>;
  }
  if (!can("rcr.open")) {
    return <p className="page" role="alert">Your role cannot propose changes in this project.</p>;
  }
  const preselected = Number(search.get("resolves"));
  return (
    <div className="page change-editor-page">
      {requirement.isError && (
        <p className="banner" role="alert">
          The requirement could not be refreshed. Your text is kept; try again before opening the request.
        </p>
      )}
      {/* Keyed by requirement: another requirement starts a fresh form, a refresh of this one does not. */}
      <NewChangeForm
        key={requirement.data.requirement_id}
        requirement={requirement.data}
        preselected={Number.isInteger(preselected) && preselected > 0 ? [preselected] : []}
        blocked={requirement.isError}
      />
    </div>
  );
}

/** Starting a change from the Change requests tab: pick the requirement here, so nobody has to
 *  go through the map or an issue first. */
function RequirementPicker({ projectId, canOpen }: { projectId: string; canOpen: boolean }) {
  const navigate = useNavigate();
  const requirements = useRequirements(projectId, { limit: 200, offset: 0 });
  const [picked, setPicked] = useState("");
  const [query, setQuery] = useState("");
  const needle = query.trim().toLowerCase();
  const options = (requirements.data?.items ?? []).filter(
    (r) => !needle || r.body.toLowerCase().includes(needle) || (r.source_req_id ?? "").toLowerCase().includes(needle),
  );
  return (
    <div className="page">
      <h1>New change request</h1>
      {!canOpen && <p role="alert">Your role cannot propose changes in this project.</p>}
      <form
        className="form-stack"
        onSubmit={(event) => {
          event.preventDefault();
          if (picked) navigate(`?requirement=${picked}`, { replace: true });
        }}
      >
        <p className="muted">Which requirement should change? You can also start from the map or an issue.</p>
        <label>
          Search requirements
          <input className="input" value={query} onChange={(e) => setQuery(e.target.value)} placeholder="ID or words…" />
        </label>
        <label>
          Requirement
          <select value={picked} onChange={(e) => setPicked(e.target.value)} size={8} required>
            {options.map((r) => (
              <option key={r.requirement_id} value={r.requirement_id}>
                {r.source_req_id ?? "Unnumbered"} — {r.body.length > 90 ? `${r.body.slice(0, 89)}…` : r.body}
              </option>
            ))}
          </select>
        </label>
        <div className="row-actions">
          <Button type="submit" variant="primary" disabled={!picked || !canOpen}>
            Continue
          </Button>
        </div>
      </form>
    </div>
  );
}

function NewChangeForm({
  requirement,
  preselected,
  blocked,
}: {
  requirement: RequirementDetail;
  preselected: number[];
  blocked: boolean;
}) {
  const { workspaceId = "", projectId = "" } = useParams();
  const navigate = useNavigate();
  const notify = useToast();
  const open = useOpenChangeRequest(requirement.requirement_id);
  // The version and text the author is editing. A refresh to a newer version does not move it:
  // the author decides when to take the new text as the base (the server refuses a stale base).
  const [base, setBase] = useState({ version: requirement.current_version, body: requirement.body });
  // US-45: opened by accepting an AI suggestion for this requirement.
  const state = useLocation().state as { prefill?: Prefill } | null;
  const prefill = state?.prefill?.requirement_id === requirement.requirement_id ? state.prefill : null;
  const [kind, setKind] = useState<ChangeKind>("modify");
  const [text, setText] = useState(prefill?.proposed_body ?? requirement.body);
  const [reason, setReason] = useState(prefill ? "Resolves the finding with the accepted AI suggestion" : "");
  const [resolves, setResolves] = useState<number[]>(preselected);
  const issues = useIssues(projectId, { status: "open", requirement: requirement.requirement_id, limit: 50, offset: 0 });
  const listed = new Set((issues.data?.items ?? []).map((issue) => issue.number));
  // Selected but not on the list (e.g. ?resolves= named another issue, or the list is still
  // loading or failed): every number that will be sent stays visible and can be unchecked.
  const unlisted = resolves.filter((n) => !listed.has(n));
  const unlistedNote = issues.isSuccess
    ? "not one of this requirement's open issues; uncheck to leave it out"
    : issues.isError
      ? "the issue list could not be loaded, so it is not checked yet; uncheck to leave it out"
      : "checking…";
  const saving = open.isPending;
  const label = requirement.source_req_id ?? "the requirement";
  const blank = kind === "modify" && !text.trim();
  const unchanged = kind === "modify" && text.trim() === base.body.trim();
  const placeholders = kind === "modify" && text.includes(TBD);
  const moved = requirement.current_version !== base.version;
  const root = `/w/${workspaceId}/p/${projectId}`;

  const submit = (draft: boolean) =>
    open.mutate(
      {
        kind,
        proposed_body: kind === "modify" ? text.trim() : undefined,
        reason: reason.trim(),
        base_version: base.version,
        resolves,
        draft,
        source_suggestion_id: prefill?.source_suggestion_id,
      },
      {
        onSuccess: (change) => {
          notify(`${change.key} ${draft ? "saved as a draft" : "opened"}`, "success");
          navigate(`${root}/changes/${change.id}`);
        },
        onError: (error) => notify(error instanceof ApiError ? error.message : "Could not open the change request", "error"),
      },
    );

  return (
    <form
      className="form-stack change-editor"
      aria-label={`Propose a change to ${label}`}
      onSubmit={(event) => {
        event.preventDefault();
        submit(false);
      }}
    >
      <p>
        <Link to={`${root}/changes`}>← Change requests</Link>
      </p>
      <h1>
        Propose a change to <span className="mono">{label}</span>{" "}
        <span className="muted small">(base v{base.version})</span>
      </h1>
      {moved && (
        <div className="banner" role="status">
          <p>
            {label} is at v{requirement.current_version} now. Read what changed since v{base.version}, then take it as
            your base; your proposal is kept.
          </p>
          <WordDiff before={base.body} after={requirement.body} label={`Changes from v${base.version} to v${requirement.current_version}`} />
          <Button
            size="sm"
            variant="ghost"
            disabled={saving}
            onClick={() => setBase({ version: requirement.current_version, body: requirement.body })}
          >
            Use v{requirement.current_version} as the base
          </Button>
        </div>
      )}
      <fieldset className="decision">
        <legend>Kind</legend>
        <label className="checkbox">
          <input type="radio" name="kind" checked={kind === "modify"} disabled={saving} onChange={() => setKind("modify")} />{" "}
          Modify
        </label>
        <label className="checkbox">
          <input
            type="radio"
            name="kind"
            checked={kind === "deprecate"}
            disabled={saving}
            onChange={() => setKind("deprecate")}
          />{" "}
          Deprecate
        </label>
      </fieldset>
      {prefill && (
        <p className="banner" role="status">
          Suggested by AI, accepted by you. Review it before opening: people decide.
        </p>
      )}
      {placeholders && (
        <p role="alert">Replace every {TBD} with the value it stands for before opening the request.</p>
      )}
      {kind === "modify" ? (
        <ProposalText current={base.body} text={text} onChange={setText} readOnly={saving} />
      ) : (
        <p className="muted">
          {label} leaves the baseline when this merges; its text stays in the version history.
        </p>
      )}
      <label>
        Reason (required)
        <textarea
          rows={2}
          required
          minLength={3}
          maxLength={4000}
          value={reason}
          readOnly={saving} // a later edit would not be in the request already sent
          onChange={(e) => setReason(e.target.value)}
        />
      </label>
      {(issues.data?.items ?? []).length > 0 && (
        <fieldset>
          <legend>Resolves</legend>
          {(issues.data?.items ?? []).map((issue) => (
            <label key={issue.id} className="checkbox">
              <input
                type="checkbox"
                checked={resolves.includes(issue.number)}
                disabled={saving}
                onChange={(e) =>
                  setResolves(e.target.checked ? [...resolves, issue.number] : resolves.filter((n) => n !== issue.number))
                }
              />
              <span className="mono">{issue.key}</span> {issue.title}
            </label>
          ))}
        </fieldset>
      )}
      {unlisted.length > 0 && (
        <fieldset>
          <legend>Also resolves</legend>
          {unlisted.map((number) => (
            <label key={number} className="checkbox">
              <input
                type="checkbox"
                checked
                disabled={saving}
                onChange={() => setResolves(resolves.filter((n) => n !== number))}
              />{" "}
              <span className="mono">ISS-{number}</span> <span className="muted small">({unlistedNote})</span>
            </label>
          ))}
        </fieldset>
      )}
      {kind === "modify" && (
        <AuthoringPanel projectId={projectId} text={text} requirementId={requirement.requirement_id} onUseWording={setText} />
      )}
      <Preflight requirement={requirement} kind={kind} resolving={resolves.length} />
      <div className="row-actions">
        <Button
          disabled={blocked || blank || unchanged || placeholders || reason.trim().length < 3}
          loading={open.isPending}
          onClick={() => submit(true)}
        >
          Save as draft
        </Button>
        <Button
          type="submit"
          variant="primary"
          disabled={blocked || blank || unchanged || placeholders}
          loading={open.isPending}
        >
          Open change request
        </Button>
      </div>
      {blank && <p className="muted small">Write the proposed text, or choose Deprecate.</p>}
      {!blank && unchanged && <p className="muted small">Change the text to propose a modification.</p>}
    </form>
  );
}

function ProposalText({
  current,
  text,
  onChange,
  readOnly = false,
}: {
  current: string;
  text: string;
  onChange: (text: string) => void;
  readOnly?: boolean;
}) {
  return (
    <>
      <label>
        Proposed text
        <textarea rows={4} required maxLength={4000} value={text} readOnly={readOnly} onChange={(e) => onChange(e.target.value)} />
      </label>
      <div>
        <span className="eyebrow">Diff</span>
        <WordDiff before={current} after={text} label="Your changes" />
      </div>
    </>
  );
}

/** Pre-flight (no LLM): what the change touches and who will be asked to review, before opening. */
function Preflight({ requirement, kind, resolving }: { requirement: RequirementDetail; kind: ChangeKind; resolving: number }) {
  const { workspaceId } = useParams();
  const impact = useImpact(requirement.requirement_id, kind);
  const members = useMembers(workspaceId);
  const names = new Map((members.data ?? []).map((m) => [m.user.id, m.user.full_name]));
  const affected = impact.data?.affected ?? [];
  const direct = affected.filter((a) => a.depth === 1).length;
  const reviewers = new Set([...(requirement.owner_id ? [requirement.owner_id] : []), ...(impact.data?.owners ?? [])]);

  return (
    <section aria-label="Pre-flight" className="preflight">
      <h2 className="eyebrow">Before you open it</h2>
      {impact.isLoading ? (
        <p className="muted small">Working out what this touches…</p>
      ) : impact.isError && !impact.data ? (
        <p className="muted small" role="alert">
          What this touches could not be worked out right now. The full checks still run once it is open.
        </p>
      ) : (
        <ul className="readiness">
          {resolving > 0 && (
            <li>
              <span aria-hidden="true">✓</span> Resolves {resolving} issue{resolving === 1 ? "" : "s"}
            </li>
          )}
          <li>
            <span aria-hidden="true">ⓘ</span> {affected.length} affected requirement{affected.length === 1 ? "" : "s"} ({direct}{" "}
            direct, {affected.length - direct} two steps away)
          </li>
          {requirement.is_protected && (
            <li>
              <span aria-hidden="true">⚑</span> Protected: a compliance reviewer must approve
            </li>
          )}
          <li>
            <span aria-hidden="true">○</span> Reviewers (auto):{" "}
            {reviewers.size === 0
              ? "the project's reviewers"
              : [...reviewers].map((id) => names.get(id) ?? "a member").join(" · ")}
          </li>
        </ul>
      )}
      <p className="muted small">Full checks run once it is open; analysis can miss conflicts.</p>
    </section>
  );
}

export interface EditProposalProps {
  change: ChangeRequest;
  onDone: () => void;
}

/** The proposer edits an open request (a new revision: earlier approvals are dismissed, FR-98) or,
 *  when another request merged first, writes it against the current version ("Update request"). */
export function EditProposal({ change, onDone }: EditProposalProps) {
  const update = useUpdateChangeRequest(change.id);
  const notify = useToast();
  const rebase = change.base_version !== change.requirement.current_version;
  const [text, setText] = useState(change.proposed_body ?? "");
  const [reason, setReason] = useState(change.reason);
  const unchanged = change.kind === "modify" && text.trim() === change.current_body.trim();

  return (
    <form
      className="form-stack change-editor"
      aria-label="Edit the proposal"
      onSubmit={(event) => {
        event.preventDefault();
        update.mutate(
          {
            proposed_body: change.kind === "modify" ? text.trim() : undefined,
            reason: reason.trim(),
            rebase: rebase || undefined,
          },
          {
            onSuccess: (next) => {
              notify(`${next.key} is now revision ${next.proposal_revision}; the checks run again`, "success");
              onDone();
            },
            onError: (error) => notify(error instanceof ApiError ? error.message : "Could not save it", "error"),
          },
        );
      }}
    >
      {rebase && (
        <p className="muted small">
          This saves it against v{change.requirement.current_version}, the current text.
        </p>
      )}
      {change.kind === "modify" && (
        <ProposalText current={change.current_body} text={text} onChange={setText} readOnly={update.isPending} />
      )}
      <label>
        Reason
        <textarea
          rows={2}
          required
          minLength={3}
          maxLength={4000}
          value={reason}
          readOnly={update.isPending}
          onChange={(e) => setReason(e.target.value)}
        />
      </label>
      <div className="row-actions">
        <Button variant="ghost" onClick={onDone}>
          Cancel
        </Button>
        <Button type="submit" variant="primary" disabled={unchanged} loading={update.isPending}>
          {rebase ? "Update request" : "Save new revision"}
        </Button>
      </div>
    </form>
  );
}
