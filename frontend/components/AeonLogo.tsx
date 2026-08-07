export default function AeonLogo() {
  return (
<svg
    width="40"
    height="40"
    viewBox="0 0 40 40"
    fill="none"
    xmlns="http://www.w3.org/2000/svg"
    className="shrink-0"
  >
    <defs>
      <linearGradient id="lg-core" x1="0" y1="0" x2="1" y2="1">
        <stop offset="0%" stopColor="#c084fc" />
        <stop offset="100%" stopColor="#fb7185" />
      </linearGradient>
      <filter id="gs" x="-50%" y="-50%" width="200%" height="200%">
        <feGaussianBlur stdDeviation="0.5" result="b" />
        <feMerge><feMergeNode in="b" /><feMergeNode in="SourceGraphic" /></feMerge>
      </filter>
    </defs>

    <path d="M14 26 L20 10 L26 26" stroke="url(#lg-core)" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" fill="none" opacity="0.8" filter="url(#gs)" />
  </svg>
  );
}
