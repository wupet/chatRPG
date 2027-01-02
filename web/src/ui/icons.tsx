const PATHS = {
  adjust: "M5 4v7M5 15v5M12 4v3M12 11v9M19 4v9M19 17v3M3 13h4M10 9h4M17 15h4",
  back: "M15 5l-7 7 7 7",
  chats: "M4 5h16v11H9l-5 4z",
  // One page in front of another.
  copies: "M8 8h12v12H8zM16 8V4H4v12h4",
  close: "M6 6l12 12M18 6L6 18",
  down: "M6 9l6 6 6-6",
  edit: "M4 20l1-4L16 5l3 3L8 19zM14 7l3 3",
  flag: "M6 21V4M6 5c4-2 7 2 12 0v9c-5 2-8-2-12 0",
  guide: "M12 6c-2-1.5-5-2-8-2v14c3 0 6 .5 8 2 2-1.5 5-2 8-2V4c-3 0-6 .5-8 2zM12 6v14",
  // A notebook with a ribbon.
  memory: "M6 4h12v16H6zM9 4v16M12 8h3M12 12h3",
  more: "M5 12h.01M12 12h.01M19 12h.01",
  person: "M12 4a4 4 0 100 8 4 4 0 000-8zM4.5 20c.5-4 3.5-5.5 7.5-5.5s7 1.5 7.5 5.5",
  plus: "M12 5v14M5 12h14",
  search: "M11 4a7 7 0 100 14 7 7 0 000-14zM16 16l4.5 4.5",
  settings: "M4 7h9M17 7h3M4 17h3M11 17h9M15 4.5v5M9 14.5v5",
  sidebar: "M4 5h16v14H4zM10 5v14",
  stop: "M7 7h10v10H7z",
  trash: "M5 7h14M10 7V4h4v3M7 7l1 13h8l1-13",
  up: "M12 19V5M6 11l6-6 6 6",
  worlds: "M12 3a9 9 0 100 18 9 9 0 000-18zM3 12h18M12 3c3 3 3 15 0 18M12 3c-3 3-3 15 0 18",
  again: "M19 8a8 8 0 10.8 6M19 3v5h-5",
  // Someone leaning in from beside the page: talking to the storyteller, not in the story.
  aside: "M10 4H4v16h9M7 8h3M7 12h2M13 5h8v7h-4l-3 3v-3h-1z",
  branch: "M7 4v16M7 15c0-5 10-3 10-10M13.5 8L17 4.5 20.5 8",
  next: "M10 6l6 6-6 6",
  previous: "M14 6l-6 6 6 6",
  quill: "M20 4c-8 0-13 5-14 13l-2 3M6 17c6 0 9-2 10-6M11 12h6",
  redo: "M16 5l4 4-4 4M20 9H10a5 5 0 000 10h3",
  undo: "M8 5L4 9l4 4M4 9h10a5 5 0 010 10h-3",
};
export type IconName = keyof typeof PATHS;

export function Icon({ name }: { name: IconName }) {
  return (
    <svg className={name === "more" ? "icon dots" : "icon"} viewBox="0 0 24 24" aria-hidden="true">
      <path d={PATHS[name]} />
    </svg>
  );
}

interface ButtonProps extends React.ComponentProps<"button"> {
  icon: IconName;
  /** Read out by screen readers, and shown when the pointer rests on the button. */
  label: string;
  tip?: "bottom" | "right" | "top";
}

export function IconButton({ icon, label, tip = "bottom", className = "", ...rest }: ButtonProps) {
  return (
    <button
      type="button"
      {...rest}
      className={`icon-button ${className}`}
      aria-label={label}
      data-tip={label}
      data-side={tip}
    >
      <Icon name={icon} />
    </button>
  );
}
