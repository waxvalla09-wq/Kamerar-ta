import type { SVGProps } from "react";

/** Bölüm simgeleri. 24 px ızgara, 1,5 px çizgi; dolu nokta bölümün "etkin öğesini" gösterir. */
const I = ({ children, ...p }: SVGProps<SVGSVGElement>) => (
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden {...p}>
    {children}
  </svg>
);
type P = SVGProps<SVGSVGElement>;

export const CommandIcon = (p: P) => (
  <I {...p}>
    <path d="M4 17.5a9 9 0 1 1 16 0" />
    <path d="M7.6 15.4a5 5 0 1 1 8.8 0" />
    <path d="m12 13 4.4-5" />
    <circle cx="12" cy="13" r="1.2" fill="currentColor" stroke="none" />
    <path d="M6 20.5h12" />
  </I>
);
export const LabIcon = (p: P) => (
  <I {...p}>
    <path d="M6 9.5h10.5l2 3.5H5z" />
    <path d="M8.5 9.5V4.8h3.4" />
    <path d="M11.5 13 6 16.2m5.5-3.2 6.5 3.2" />
    <circle cx="5" cy="18" r="2.4" />
    <circle cx="12" cy="18" r="2.4" />
    <circle cx="19" cy="18" r="2.4" />
    <circle cx="13.1" cy="4.8" r="1" fill="currentColor" stroke="none" />
  </I>
);
export const CameraIcon = (p: P) => (
  <I {...p}>
    <circle cx="12" cy="12" r="8.5" />
    <path d="m12 3.5 4.1 7.1M20.3 10.3h-8.2M19.2 16.5l-4.1-7.1M12 20.5l-4.1-7.1M3.7 13.7h8.2M4.8 7.5l4.1 7.1" />
  </I>
);
export const SimIcon = (p: P) => (
  <I {...p}>
    <path d="M2.5 18.5c2.5-1 3.5-4.5 6-4.5 2 0 2.5 2.5 5 2.5 3 0 4-3.5 8-3.5" />
    <path d="M13.5 16.5v-10l5 2.2-5 2.3" />
    <ellipse cx="7.5" cy="18.8" rx="2.2" ry=".9" />
  </I>
);
export const MerakIcon = (p: P) => (
  <I {...p}>
    <path d="m4 6.5 5.5 3L14 8l5.5 4.5-3 6-6.5-2.5L14 8" />
    <circle cx="4" cy="6.5" r="1.3" fill="var(--rail-bg, #070c14)" />
    <circle cx="9.5" cy="9.5" r="1.3" fill="var(--rail-bg, #070c14)" />
    <circle cx="19.5" cy="12.5" r="1.3" fill="var(--rail-bg, #070c14)" />
    <circle cx="16.5" cy="18.5" r="1.3" fill="var(--rail-bg, #070c14)" />
    <circle cx="10" cy="16" r="1.3" fill="var(--rail-bg, #070c14)" />
    <circle cx="14" cy="8" r="2" fill="currentColor" stroke="none" />
  </I>
);
export const PartsIcon = (p: P) => (
  <I {...p}>
    <path d="m12 3 7.5 4.3v8.6L12 20.2l-7.5-4.3V7.3z" />
    <circle cx="12" cy="11.6" r="3" />
  </I>
);
export const GuideIcon = (p: P) => (
  <I {...p}>
    <path d="M4 19.5h5v-5h5v-5h5" />
    <path d="m15.5 5 1.7-1.7 3 3L18.5 8" />
    <circle cx="6.5" cy="16" r="1" fill="currentColor" stroke="none" />
    <circle cx="11.5" cy="11" r="1" fill="currentColor" stroke="none" />
  </I>
);
export const SoftwareIcon = (p: P) => (
  <I {...p}>
    <rect x="3" y="4.5" width="18" height="15" rx="1.5" />
    <path d="m7 10 2.5 2.3L7 14.5M12 15h4.5" />
  </I>
);
export const LiveIcon = (p: P) => (
  <I {...p}>
    <path d="M12 13v7.5M8.5 20.5h7" />
    <path d="M8.3 14.7a5.2 5.2 0 1 1 7.4 0M5.5 17.5a9.2 9.2 0 1 1 13 0" />
    <circle cx="12" cy="11" r="1.6" fill="currentColor" stroke="none" />
  </I>
);
export const DocsIcon = (p: P) => (
  <I {...p}>
    <path d="M6 3.5h8.5L19 8v12.5H6z" />
    <path d="M14.5 3.5V8H19M9 12h7M9 15h7M9 18h4" />
  </I>
);
export const SystemIcon = (p: P) => (
  <I {...p}>
    <path d="M12 3.2 19 6v5.5c0 4.2-2.9 7.4-7 9.3-4.1-1.9-7-5.1-7-9.3V6z" />
    <path d="M12 9.5v4" />
    <circle cx="12" cy="8.3" r="1.1" fill="currentColor" stroke="none" />
    <path d="M10 15.5h4" />
  </I>
);

export function Emblem({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 48 48" fill="none" className={className} aria-hidden>
      <path d="M6 34 20 14l6 8.6L30.5 17 42 34" stroke="var(--color-ink)" strokeWidth="2.2" strokeLinejoin="round" strokeLinecap="round" />
      <path d="M15.6 20.3 20 24l3.4-4.6" stroke="var(--color-ink)" strokeWidth="1.6" strokeLinejoin="round" />
      <path d="M4.5 29.5C10 40.5 34 42 43.5 26.5" stroke="var(--color-cyan)" strokeWidth="1.8" strokeLinecap="round" />
      <circle cx="37.2" cy="33.2" r="2.6" fill="var(--color-amber)" />
    </svg>
  );
}
