import { to, type Route } from "./routes";
import { useShelf } from "./shelf";
import { Cover } from "./ui/Cover";
import { Icon, IconButton, type IconName } from "./ui/icons";
import { setPreferences, usePreferences } from "./ui/preferences";

const RECENT = 12;

/** Down the side on a laptop, and along the bottom on a phone. */
export function Sidebar({ route }: { route: Route }) {
  const { collapsed } = usePreferences();
  const { stories } = useShelf();
  const recent = stories?.filter((story) => !story.problem).slice(0, RECENT) ?? [];
  const { page } = route;

  const item = (href: string, icon: IconName, label: string, here: boolean, extra = "") => (
    <a
      className={`nav ${extra}`}
      href={href}
      aria-label={label}
      aria-current={here ? "page" : undefined}
      data-tip={collapsed ? label : undefined}
      data-side="right"
    >
      <Icon name={icon} />
      <span className="nav-label">{label}</span>
    </a>
  );

  return (
    <nav className="sidebar" aria-label="Main">
      <IconButton
        icon="sidebar"
        label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
        tip="right"
        className="toggle"
        aria-expanded={!collapsed}
        onClick={() => setPreferences({ collapsed: !collapsed })}
      />
      {item(to.worlds, "plus", "New chat", false, "new")}
      {item(to.worlds, "worlds", "Worlds", page === "worlds" || page === "world")}
      {item(to.chats, "chats", "My chats", page === "chats" || page === "trash")}
      {item(to.characters, "person", "My characters", page === "characters")}
      <div className="recent">
        {recent.length > 0 && <h2>Recent</h2>}
        <ul>
          {recent.map((story) => (
            <li key={story.id}>
              <a
                className="nav"
                href={to.story(story.id)}
                aria-current={
                  route.page === "story" && route.id === story.id ? "page" : undefined
                }
              >
                <Cover cover={story.cover} />
                <span className="two-lines">
                  <span>{story.title}</span>
                  {story.world !== story.title && <span className="meta">{story.world}</span>}
                </span>
              </a>
            </li>
          ))}
        </ul>
      </div>
      {item(to.settings, "settings", "Settings", page === "settings" || page === "guide")}
    </nav>
  );
}
