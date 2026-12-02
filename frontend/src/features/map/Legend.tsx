/** What the map's shapes, borders and lines mean, in words (US-14, NFR-29: never colour alone). */
export function Legend() {
  return (
    <details className="map-legend" open>
      <summary>Legend</summary>
      <dl>
        <dt>Colour</dt>
        <dd>
          <span className="swatch swatch-approved">Approved</span> <span className="swatch swatch-proposed">Proposed</span>{" "}
          <span className="swatch swatch-review">Under review</span> <span className="swatch swatch-conflict">Open conflict</span>{" "}
          <span className="swatch swatch-retired">Rejected / deprecated</span>
        </dd>
        <dt>Shape</dt>
        <dd>Rounded box: functional · oval: non-functional · diamond: constraint</dd>
        <dt>Border</dt>
        <dd>Solid: approved or implemented · dashed: proposed or under review · dotted: rejected or deprecated · thick: protected</dd>
        <dt>Lines</dt>
        <dd>
          <span className="legend-line legend-conflict" aria-hidden="true" /> Solid red: conflict ·{" "}
          <span className="legend-line legend-duplicate" aria-hidden="true" /> dashed teal: possible
          duplicate · arrow: depends on ·{" "}
          <span className="legend-swatch legend-line legend-link" aria-hidden="true" /> grey dotted: a link a person
          added · thicker: high severity
        </dd>
        <dt>Badges</dt>
        <dd>“?” after the ID: ambiguous wording · “…”: missing information</dd>
        <dt>Hover</dt>
        <dd>Point at a requirement to light up what it is connected to.</dd>
      </dl>
    </details>
  );
}
