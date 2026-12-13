// TypeBadge.jsx — a small coloured label for a detected column type (phone, email, ...).
// The colour comes from CSS: .type-badge.t-phone, .type-badge.t-email, ...
export default function TypeBadge({ type }) {
  return <span className={`type-badge t-${type}`}>{type.replace("_", " ")}</span>;
}
