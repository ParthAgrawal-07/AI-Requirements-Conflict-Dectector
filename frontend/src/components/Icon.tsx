// Inline stroke icons for the shell and lists. Drawn here rather than pulled from an icon package so
// the kit adds no dependency; every icon is decorative and hidden from assistive technology.

export type IconName =
  | "home"
  | "map"
  | "list"
  | "findings"
  | "issues"
  | "changes"
  | "baselines"
  | "insights"
  | "projects"
  | "members"
  | "plus"
  | "file"
  | "search"
  | "upload"
  | "shield"
  | "settings"
  | "bell"
  | "inbox"
  | "user"
  | "at"
  | "eye";

const PATHS: Record<IconName, string> = {
  home: "M3 7.5 8 3.5l5 4V13H9.5V9.5h-3V13H3z",
  map: "M2.5 4.5 6 3l4 1.5 3.5-1.5v8.5L10 13 6 11.5 2.5 13zM6 3v8.5M10 4.5V13",
  list: "M6 4.5h7.5M6 8h7.5M6 11.5h7.5M2.5 4.5h1M2.5 8h1M2.5 11.5h1",
  findings: "M4.5 6a2 2 0 1 0 0-.01M11.5 12a2 2 0 1 0 0-.01M6 7.3l4 3.4",
  issues: "M8 2.5a5.5 5.5 0 1 0 0 11 5.5 5.5 0 0 0 0-11zM8 5.2v3.3M8 10.7v.1",
  changes: "M4.5 2.5v11M4.5 13.5a1.5 1.5 0 1 0 0-.01M11.5 4.5a1.5 1.5 0 1 0 0-.01M11.5 6v2.5a2 2 0 0 1-2 2h-5",
  baselines: "M8 2.5 13.5 5.5 8 8.5 2.5 5.5zM2.5 8.5 8 11.5l5.5-3M2.5 11 8 14l5.5-3",
  insights: "M2.5 13.5h11M4.5 11V8M8 11V4.5M11.5 11V6.5",
  projects: "M2.5 4.5a1 1 0 0 1 1-1h3l1.5 1.5h4.5a1 1 0 0 1 1 1v6.5a1 1 0 0 1-1 1h-9a1 1 0 0 1-1-1z",
  members: "M6 7.5a2.5 2.5 0 1 0 0-5 2.5 2.5 0 0 0 0 5zM1.5 13.5c.5-2.4 2.2-3.8 4.5-3.8s4 1.4 4.5 3.8M10.5 3a2.3 2.3 0 0 1 0 4.4M12 9.9c1.3.5 2.2 1.7 2.5 3.6",
  plus: "M8 3v10M3 8h10",
  file: "M4 2.5h5L12.5 6v7.5H4zM9 2.5V6h3.5M6 9h4.5M6 11.5h3",
  search: "M7 12a5 5 0 1 0 0-10 5 5 0 0 0 0 10zM13.5 13.5 10.6 10.6",
  upload: "M8 10.5V3M5 6l3-3 3 3M3 10.5v2a1 1 0 0 0 1 1h8a1 1 0 0 0 1-1v-2",
  shield: "M8 2 13 4v4c0 3-2.2 5.1-5 6-2.8-.9-5-3-5-6V4zM5.8 8l1.6 1.6L10.4 6.6",
  inbox: "M2.5 9 4.2 3.5h7.6L13.5 9v3.5a1 1 0 0 1-1 1h-9a1 1 0 0 1-1-1zM2.5 9h3l1 1.5h3l1-1.5h3",
  user: "M8 7.5a2.5 2.5 0 1 0 0-5 2.5 2.5 0 0 0 0 5zM3 13.5c.6-2.6 2.6-4 5-4s4.4 1.4 5 4",
  at: "M10.5 8a2.5 2.5 0 1 1-5 0 2.5 2.5 0 0 1 5 0zM10.5 8v1.3a1.7 1.7 0 0 0 3.4 0V8a5.9 5.9 0 1 0-2.4 4.8",
  eye: "M1.5 8S4 3.5 8 3.5 14.5 8 14.5 8 12 12.5 8 12.5 1.5 8 1.5 8zM8 10a2 2 0 1 0 0-4 2 2 0 0 0 0 4z",
  bell: "M4 11V7a4 4 0 1 1 8 0v4l1.2 1.5H2.8zM6.5 14h3",
  settings: "M8 10a2 2 0 1 0 0-4 2 2 0 0 0 0 4zM8 1.8v1.7M8 12.5v1.7M1.8 8h1.7M12.5 8h1.7M3.6 3.6l1.2 1.2M11.2 11.2l1.2 1.2M3.6 12.4l1.2-1.2M11.2 4.8l1.2-1.2",
};

export interface IconProps {
  name: IconName;
  size?: number;
}

export function Icon({ name, size = 16 }: IconProps) {
  return (
    <svg
      className="icon"
      width={size}
      height={size}
      viewBox="0 0 16 16"
      fill="none"
      stroke="currentColor"
      strokeWidth={1.5}
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      focusable="false"
    >
      <path d={PATHS[name]} />
    </svg>
  );
}
