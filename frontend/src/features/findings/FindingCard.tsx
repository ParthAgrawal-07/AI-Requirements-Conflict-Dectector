import { Badge } from "../../components/Badge";
import { SourceBadge } from "../../components/SourceBadge";
import { ProtectedBadge } from "../compliance/ProtectedBadge";
import { CATEGORY_ICONS, STATUS_LABEL, type Finding } from "./api";
import { SeverityBadge } from "./SeverityBadge";

export interface FindingCardProps {
  finding: Finding;
  onOpen?: (finding: Finding) => void;
}

/** A finding in a list (US-07): category badge, severity (how bad, US-08) beside confidence 0–100%
 *  (how sure), the low-confidence marker, the explanation and the requirement IDs involved.
 *  "AI" says who produced it (DR-04). */
export function FindingCard({ finding, onOpen }: FindingCardProps) {
  const labels = finding.requirements.map((r) => r.label ?? "unnumbered requirement");
  return (
    <article
      className="card finding-card"
      data-category={finding.category}
      aria-label={`${finding.category} finding about ${labels.join(" and ")}`}
    >
      <header className="finding-header">
        <Badge tone={finding.category === "Conflicting" ? "conflict" : "proposed"} icon={CATEGORY_ICONS[finding.category]}>
          {finding.category}
        </Badge>
        <SeverityBadge finding={finding} />
        {finding.requirements.some((requirement) => requirement.is_protected) && (
          <ProtectedBadge compact />
        )}
        <span className="confidence-meter" title="How sure the analysis is that the category is right">
          <span className="confidence-meter-track" aria-hidden="true">
            <span style={{ width: `${finding.confidence_percent}%` }} />
          </span>
          <span className="confidence">{finding.confidence_percent}% confidence</span>
        </span>
        {/* Who found it (NFR-17): rule checks and people's concerns are not AI output. */}
        <SourceBadge source={finding.source} />
        {finding.status !== "flagged" && <Badge tone="neutral">{STATUS_LABEL[finding.status]}</Badge>}
      </header>
      {finding.low_confidence && (
        <p className="low-confidence" role="note">
          <span aria-hidden="true">⚠ </span>Low confidence — recommend manual review
        </p>
      )}
      <p className="finding-ids mono">{labels.join(finding.requirements.length === 2 ? " ↔ " : ", ")}</p>
      <p className="finding-explanation">{finding.explanation}</p>
      {onOpen && (
        <button type="button" className="btn btn-sm" onClick={() => onOpen(finding)}>
          View side by side
        </button>
      )}
    </article>
  );
}
