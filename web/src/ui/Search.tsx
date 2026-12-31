import { useRef, useState } from "react";

import { Icon, IconButton } from "./icons";

/** An icon that opens into a field. Closing it clears the search. */
export function Search({
  label,
  value,
  onChange,
}: {
  label: string;
  value: string;
  onChange: (value: string) => void;
}) {
  const [open, setOpen] = useState(false);
  const button = useRef<HTMLDivElement>(null);
  if (!open) {
    return (
      <div className="search" ref={button}>
        <IconButton icon="search" label={label} onClick={() => setOpen(true)} />
      </div>
    );
  }
  function close() {
    onChange("");
    setOpen(false);
    requestAnimationFrame(() => button.current?.querySelector("button")?.focus());
  }
  return (
    <div className="search open" role="search">
      <Icon name="search" />
      <input
        type="search"
        autoFocus
        aria-label={label}
        placeholder={label}
        value={value}
        onChange={(event) => onChange(event.target.value)}
        onKeyDown={(event) => event.key === "Escape" && close()}
      />
      <IconButton icon="close" label="Close search" onClick={close} />
    </div>
  );
}
