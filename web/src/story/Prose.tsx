import { Fragment, memo } from "react";

import { emphasis } from "./emphasis";
import { panelLines } from "./panel";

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
              run.stressed ? <em key={at}>{run.text}</em> : run.text,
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
