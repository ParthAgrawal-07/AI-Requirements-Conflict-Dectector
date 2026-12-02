/** What the map's shapes, borders and lines mean, in words (US-14, NFR-29: never colour alone). */
export function Legend() {
  return (
    <details className="map-legend">
      <summary>Legend</summary>
      <dl>
        <dt>Shape</dt>
        <dd>Rounded box: functional · oval: non-functional · diamond: constraint</dd>
        <dt>State</dt>
        <dd>
          <span className="legend-swatch legend-node approved" aria-hidden="true" /> Green stripe, solid
          border: approved or implemented (the baseline) ·{" "}
          <span className="legend-swatch legend-node proposed" aria-hidden="true" /> amber stripe, dashed
          border: proposed or under review · grey stripe, dotted and faded: rejected or deprecated · thick
          dark border: protected
        </dd>
        <dt>Glow</dt>
        <dd>
          <span className="legend-swatch legend-node glow" aria-hidden="true" /> Red glow: part of an open
          conflict
        </dd>
        <dt>Lines</dt>
        <dd>
          <span className="legend-line legend-conflict" aria-hidden="true" /> Solid red with “✕”: conflict ·{" "}
          <span className="legend-line legend-duplicate" aria-hidden="true" /> dashed teal with “=”: possible
          duplicate · plain arrow: depends on ·{" "}
          <span className="legend-swatch legend-line legend-link" aria-hidden="true" /> dotted: a link a person
          added (arrow: depends on, hollow arrow: refines, none: related to) · thicker: High severity
        </dd>
        <dt>Badges</dt>
        <dd>“?” after the ID: ambiguous wording · “…”: missing information</dd>
        <dt>Hover</dt>
        <dd>Point at a requirement to light up what it is connected to.</dd>
      </dl>
    </details>
  );
}
