import { createContext, Fragment, memo, useContext, type ReactNode } from "react";

import { emphasis } from "./emphasis";
import type { Mention } from "./names";
import { panelLines } from "./panel";

/** Lets the names in saved replies open their cards. */
export const Names = createContext<{
  find: (text: string) => Mention[];
  open: (card: string) => void;
} | null>(null);

function WithNames({ text }: { text: string }): ReactNode {
  const names = useContext(Names);
  if (!names) return text;
  return names.find(text).map((part, index) =>
    part.card === undefined ? (
      <Fragment key={index}>{part.text}</Fragment>
    ) : (
      // Not a real button, because text in those can't be selected to look it up.
      <span
        key={index}
        className="name"
        role="button"
        tabIndex={0}
        onClick={() => {
          if (window.getSelection()?.isCollapsed ?? true) names.open(part.card!);
        }}
        onKeyDown={(event) => {
          if (event.key !== "Enter" && event.key !== " ") return;
          event.preventDefault();
          names.open(part.card!);
        }}
      >
        {part.text}
      </span>
    ),
  );
}

const paragraphs = (text: string) => text.split(/\n\s*\n/).filter((part) => part.trim());

const Paragraph = memo(function Paragraph({ text }: { text: string }) {
  const panel = panelLines(text);
  if (panel) return <Panel lines={panel} />;
  return (
    <p>
      {text
        .trim()
        .split("\n")
        .map((line, index) => (
          <Fragment key={index}>
            {index > 0 && <br />}
            {emphasis(line).map((run, at) =>
              run.stressed ? (
                <em key={at}>
                  <WithNames text={run.text} />
                </em>
              ) : (
                <WithNames key={at} text={run.text} />
              ),
            )}
          </Fragment>
        ))}
    </p>
  );
});

function Panel({ lines }: { lines: string[] }) {
  return (
    <div className="panel">
      {lines.map((line, index) => (
        <span key={index}>{line}</span>
      ))}
    </div>
  );
}

export const Prose = memo(function Prose({ text }: { text: string }) {
  return paragraphs(text).map((part, index) => <Paragraph key={index} text={part} />);
});

/** A paragraph still being written. Each word is its own element, so it fades in once. */
function GrowingParagraph({ text, last }: { text: string; last: boolean }) {
  const panel = panelLines(text, last);
  if (panel) return <Panel lines={panel} />;
  return (
    <p>
      {emphasis(text, last)
        .flatMap((run) =>
          (run.text.match(/\s*\S+\s*/g) ?? [run.text]).map((word) => ({
            ...run,
            text: word,
          })),
        )
        .map((word, index) => (
          <span className={word.stressed ? "word stressed" : "word"} key={index}>
            {word.text}
          </span>
        ))}
    </p>
  );
}

export function GrowingProse({ text }: { text: string }) {
  const parts = paragraphs(text);
  return parts.map((part, index) =>
    // The paragraph before the last keeps its words, so their fades can finish.
    index >= parts.length - 2 ? (
      <GrowingParagraph key={index} text={part} last={index === parts.length - 1} />
    ) : (
      <Paragraph key={index} text={part} />
    ),
  );
}
