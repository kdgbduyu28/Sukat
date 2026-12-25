import { useState } from "react";
import { API_BASE } from "../api";
import { useAuth } from "../auth";
import { useMe } from "../hooks";
import { Panel } from "./Panel";
import { ScrollArea } from "./ScrollArea";

const EXAMPLES = [
  { title: "Brand funnel for under-35s", path: "/api/metrics/funnel/?age_band=18-24,25-34" },
  { title: "NPS by month, weighted, 3-month average", path: "/api/metrics/nps-trend/?brands=velora,lumen&weighted=true&rolling=3" },
  { title: "Crosstab: consideration of Velora by age and region", path: "/api/crosstab/?rows=age_band&cols=region&metric=consideration&brand=velora" },
  { title: "This month's findings", path: "/api/insights/" },
];

/**
 * Everything the dashboard shows comes from a documented REST API; this
 * page hands over your token and copy-paste examples to call it yourself.
 */
export function DevelopersPage() {
  const { token } = useAuth();
  const me = useMe();
  const [shown, setShown] = useState(false);
  const [copied, setCopied] = useState<string | null>(null);
  const visible = shown ? token ?? "" : `${(token ?? "").slice(0, 4)}${"•".repeat(20)}`;

  const copy = async (key: string, text: string) => {
    await navigator.clipboard?.writeText(text);
    setCopied(key);
    setTimeout(() => setCopied(null), 1500);
  };
  const curl = (path: string) => `curl -H "Authorization: Token ${shown ? token : "<your token>"}" "${API_BASE}${path}"`;

  return (
    <div className="grid gap-4">
      <span role="status" className="sr-only">{copied ? "Copied to the clipboard" : ""}</span>
      <Panel title="Your API token" subtitle="Send it as an Authorization header on every request.">
        <div className="flex flex-wrap items-center gap-2">
          <code className="select font-mono text-xs">{visible}</code>
          <button type="button" className="chip chip-off" onClick={() => setShown((v) => !v)}>
            {shown ? "Hide" : "Show"} <span className="sr-only">token</span>
          </button>
          <button type="button" className="chip chip-off" onClick={() => copy("token", token ?? "")}>
            {copied === "token" ? "Copied" : "Copy"} <span className="sr-only">token</span>
          </button>
        </div>
        <p className="muted mt-2 text-xs">
          {me.data?.visitor
            ? `This is a demo visitor account: the token stops working when the account is deleted${
                me.data.expires_at ? ` (${new Date(me.data.expires_at).toLocaleString()})` : ""
              }.`
            : "Anyone with this token can read the dashboards as you. Signing out doesn't revoke it."}{" "}
          Requests are limited to 300 a minute per IP address. The full reference, with a "Try it out" button for
          every endpoint, is in the{" "}
          <a href={`${API_BASE}/api/docs/`} target="_blank" rel="noreferrer" className="link-inline">API docs ↗</a>.
        </p>
      </Panel>

      <Panel title="Examples" subtitle="The page's own filters are the API's query parameters, so any dashboard URL translates directly.">
        <ul className="space-y-4">
          {EXAMPLES.map((example) => (
            <li key={example.path}>
              <div className="mb-1 flex items-center gap-2 text-sm">
                <span className="mr-auto font-medium">{example.title}</span>
                <button type="button" className="link text-xs" onClick={() => copy(example.path, curl(example.path))}>
                  {copied === example.path ? "Copied" : "Copy"} <span className="sr-only">command: {example.title}</span>
                </button>
              </div>
              <ScrollArea label={`Command: ${example.title}`} className="overflow-x-auto rounded-lg bg-slate-100 p-3 dark:bg-zinc-800">
                <pre className="text-xs">{curl(example.path)}</pre>
              </ScrollArea>
            </li>
          ))}
        </ul>
        <p className="muted mt-3 text-xs">
          Every answer has the same shape, <code>{"{data, meta}"}</code>, where <code>meta</code> gives the base size{" "}
          <code>n</code>, a <code>low_base</code> flag, which tables answered (<code>source</code>), whether it came from
          the cache, and how long the query took.
        </p>
      </Panel>
    </div>
  );
}
