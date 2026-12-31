import { useEffect, useRef, useState } from "react";

import { Icon, IconButton, type IconName } from "./icons";

export interface MenuItem {
  icon: IconName;
  label: string;
  danger?: boolean;
  onSelect: () => void;
}

/** Three dots that open a short list of actions. */
export function Menu({ label, items }: { label: string; items: MenuItem[] }) {
  const [open, setOpen] = useState(false);
  const element = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    const outside = (event: PointerEvent) => {
      if (!element.current?.contains(event.target as Node)) setOpen(false);
    };
    const escape = (event: KeyboardEvent) => {
      if (event.key !== "Escape") return;
      setOpen(false);
      element.current?.querySelector("button")?.focus();
    };
    document.addEventListener("pointerdown", outside);
    document.addEventListener("keydown", escape);
    return () => {
      document.removeEventListener("pointerdown", outside);
      document.removeEventListener("keydown", escape);
    };
  }, [open]);

  return (
    <div className="menu" ref={element}>
      <IconButton
        icon="more"
        label={label}
        aria-expanded={open}
        onClick={() => setOpen((now) => !now)}
      />
      {open && (
        <div className="menu-items">
          {items.map((item) => (
            <button
              key={item.label}
              type="button"
              className={item.danger ? "is-danger" : undefined}
              onClick={() => {
                // The item is about to go, so the button is where a dialog should return to.
                element.current?.querySelector("button")?.focus();
                setOpen(false);
                item.onSelect();
              }}
            >
              <Icon name={item.icon} />
              {item.label}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
