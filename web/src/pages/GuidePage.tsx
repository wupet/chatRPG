import guide from "../../../docs/guide.md?raw";
import { to } from "../routes";
import { Icon } from "../ui/icons";
import { Page } from "./Page";

/** Shows docs/guide.md. It knows only what that file uses: headings, lists, paragraphs and code. */
export function GuidePage() {
  return (
    <Page className="settings guide">
      <a className="back-link" href={to.settings}>
        <Icon name="back" />
        Settings
      </a>
      {guide
        .trim()
        .split(/\r?\n\s*\r?\n/)
        .map((block, index) => (
          <Block key={index} text={block} />
        ))}
    </Page>
  );
}

function Block({ text }: { text: string }) {
  if (text.startsWith("# ")) return <h1>{text.slice(2)}</h1>;
  if (text.startsWith("## ")) return <h2>{text.slice(3)}</h2>;
  if (text.startsWith("- "))
    return (
      <ul>
        {text.split(/\r?\n/).map((line) => (
          <li key={line}>
            <Inline text={line.slice(2)} />
          </li>
        ))}
      </ul>
    );
  return (
    <p>
      <Inline text={text} />
    </p>
  );
}

function Inline({ text }: { text: string }) {
  return text
    .split(/(`[^`]+`|\*\*[^*]+\*\*)/)
    .map((part, index) =>
      part.startsWith("`") ? (
        <code key={index}>{part.slice(1, -1)}</code>
      ) : part.startsWith("**") ? (
        <strong key={index}>{part.slice(2, -2)}</strong>
      ) : (
        part
      ),
    );
}
