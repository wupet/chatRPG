import { Fragment, memo } from "react";

const paragraphs = (text: string) => text.split(/\n\s*\n/).filter((part) => part.trim());

const Paragraph = memo(function Paragraph({ text }: { text: string }) {
  return (
    <p>
      {text
        .trim()
        .split("\n")
        .map((line, index) => (
          <Fragment key={index}>
            {index > 0 && <br />}
            {line}
          </Fragment>
        ))}
    </p>
  );
});

export const Prose = memo(function Prose({ text }: { text: string }) {
  return paragraphs(text).map((part, index) => <Paragraph key={index} text={part} />);
});

/** A paragraph still being written. Each word is its own element, so it fades in once. */
function GrowingParagraph({ text }: { text: string }) {
  return (
    <p>
      {text.match(/\S+\s*/g)?.map((word, index) => (
        <span className="word" key={index}>
          {word}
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
      <GrowingParagraph key={index} text={part} />
    ) : (
      <Paragraph key={index} text={part} />
    ),
  );
}
