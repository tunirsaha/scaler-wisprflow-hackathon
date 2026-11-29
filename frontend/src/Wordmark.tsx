export default function Wordmark() {
  return (
    <strong className="brand">
      <svg className="brand-mark" width="22" height="22" viewBox="0 0 22 22" aria-hidden="true" focusable="false">
        <g fill="currentColor">
          <rect x="2" y="8" width="3.5" height="6" rx="1.75" />
          <rect x="7.5" y="3" width="3.5" height="16" rx="1.75" />
          <rect x="13" y="6" width="3.5" height="10" rx="1.75" />
          <rect x="18.5" y="9" width="3" height="4" rx="1.5" />
        </g>
      </svg>
      <span className="word">Nirmaan<em>Voice</em>Kit</span>
    </strong>
  )
}
