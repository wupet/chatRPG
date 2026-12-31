import { useId, useLayoutEffect, useRef, type ReactNode } from "react";
import { createPortal } from "react-dom";

/** A window over the page. Escape and a click outside both close it. */
export function Dialog({
  title,
  onClose,
  shape = "",
  children,
}: {
  title: string;
  onClose: () => void;
  /** "side" leans in from the right and leaves the page visible. "wide" has room for a form. */
  shape?: "" | "side" | "wide";
  children: ReactNode;
}) {
  const element = useRef<HTMLDialogElement>(null);
  const titleId = useId();
  const pressedOutside = useRef(false);
  // A layout effect, because it closes while the dialog is still on the page. Only then does the
  // browser give the focus back to the button that opened it.
  useLayoutEffect(() => {
    const dialog = element.current;
    dialog?.showModal();
    return () => dialog?.close();
  }, []);
  // On the body, so that Enter in here can never submit a form around the button that opened it.
  return createPortal(
    <dialog
      ref={element}
      className={`dialog ${shape}`}
      aria-labelledby={titleId}
      onCancel={(event) => {
        event.preventDefault();
        onClose();
      }}
      // Both the press and the release, so selecting text past the edge doesn't close it.
      onPointerDown={(event) => {
        pressedOutside.current = event.target === element.current;
      }}
      onClick={(event) => {
        if (pressedOutside.current && event.target === element.current) onClose();
      }}
    >
      <div className="dialog-body">
        <h2 id={titleId}>{title}</h2>
        {children}
      </div>
    </dialog>,
    document.body,
  );
}
