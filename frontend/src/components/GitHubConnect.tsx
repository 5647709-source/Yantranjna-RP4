import { useEffect, useId, useMemo, useRef, useState } from "react";
import { api } from "../lib/api";
import { cx, formatDate } from "../lib/format";
import type { GitHubUser, Repo } from "../types";
import { GitHubMark, Lock, Search, Spinner } from "./icons";

interface Props {
  user: GitHubUser | null;
  repos: Repo[];
  reposLoading: boolean;
  reposError: string | null;
  selected: Repo | null;
  onSelect: (repo: Repo | null) => void;
}

export function GitHubConnect({ user, repos, reposLoading, reposError, selected, onSelect }: Props) {
  const signedIn = !!user?.authenticated;

  return (
    <section className="relative overflow-hidden rounded-2xl bg-ink p-6 text-paper sm:p-8" aria-labelledby="gh-heading">
      <div className="flex items-start gap-4">
        <GitHubMark className="mt-1 h-7 w-7 shrink-0 text-paper/90" />
        <div>
          <h2 id="gh-heading" className="text-xl font-bold">
            {signedIn ? "Pick the project to verify" : "Connect your GitHub"}
          </h2>
          <p className="mt-1 max-w-md text-sm leading-relaxed text-paper/70">
            {signedIn
              ? "Yatranjna reads its languages, commit history, and README. Your access token stays in server memory and is never saved."
              : "Yatranjna uses read access to analyze one repository you choose. Nothing is posted to GitHub on your behalf."}
          </p>
        </div>
      </div>

      <div className="mt-6">
        {user === null ? (
          <div className="flex items-center gap-2 text-sm text-paper/70">
            <Spinner className="h-4 w-4" /> Checking sign-in status…
          </div>
        ) : !signedIn ? (
          <>
            <a
              href={api.loginUrl}
              aria-disabled={!user.oauth_configured}
              onClick={(e) => !user.oauth_configured && e.preventDefault()}
              className={cx(
                "inline-flex items-center gap-3 rounded-lg bg-paper px-5 py-3 font-semibold text-ink transition-transform",
                user.oauth_configured ? "hover:-translate-y-0.5" : "cursor-not-allowed opacity-50",
              )}
            >
              <GitHubMark className="h-5 w-5" />
              Sign in with GitHub
            </a>
            {!user.oauth_configured && (
              <p className="mt-3 text-sm text-ochre-soft">
                GitHub sign-in isn't configured on the server yet. Add GITHUB_CLIENT_ID and GITHUB_CLIENT_SECRET to backend/.env.
              </p>
            )}
          </>
        ) : (
          <RepoCombobox repos={repos} loading={reposLoading} error={reposError} selected={selected} onSelect={onSelect} />
        )}
      </div>
    </section>
  );
}

function RepoCombobox({
  repos,
  loading,
  error,
  selected,
  onSelect,
}: {
  repos: Repo[];
  loading: boolean;
  error: string | null;
  selected: Repo | null;
  onSelect: (repo: Repo | null) => void;
}) {
  const [query, setQuery] = useState("");
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(0);
  const listId = useId();
  const listRef = useRef<HTMLUListElement>(null);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    return q ? repos.filter((r) => r.full_name.toLowerCase().includes(q) || r.description?.toLowerCase().includes(q)) : repos;
  }, [repos, query]);

  useEffect(() => setActive(0), [query]);
  useEffect(() => {
    listRef.current?.querySelector<HTMLElement>(`[data-index="${active}"]`)?.scrollIntoView({ block: "nearest" });
  }, [active]);

  if (loading) {
    return (
      <div className="flex items-center gap-2 text-sm text-paper/70">
        <Spinner className="h-4 w-4" /> Loading your repositories…
      </div>
    );
  }
  if (error) return <p className="rounded-lg bg-wax/20 p-3 text-sm text-paper">{error}</p>;

  if (selected && !open) {
    return (
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-paper/20 bg-paper/5 p-4">
        <div className="min-w-0">
          <p className="flex items-center gap-2 truncate font-semibold">
            {selected.private && <Lock className="h-4 w-4 shrink-0 text-seal-bright" />}
            {selected.full_name}
          </p>
          <p className="mt-0.5 truncate text-sm text-paper/60">{selected.description || "No description"}</p>
        </div>
        <button
          type="button"
          onClick={() => {
            setOpen(true);
            setQuery("");
          }}
          className="rounded-md border border-paper/30 px-3 py-1.5 text-sm font-semibold hover:bg-paper/10"
        >
          Change
        </button>
      </div>
    );
  }

  const choose = (repo: Repo) => {
    onSelect(repo);
    setOpen(false);
  };

  return (
    <div className="relative">
      <label htmlFor={`${listId}-input`} className="sr-only">
        Search your repositories
      </label>
      <div className="flex items-center gap-2 rounded-lg bg-paper px-3 text-ink">
        <Search className="h-4 w-4 text-ink-faint" />
        <input
          id={`${listId}-input`}
          role="combobox"
          aria-expanded={true}
          aria-controls={listId}
          aria-activedescendant={filtered[active] ? `${listId}-${filtered[active].id}` : undefined}
          autoComplete="off"
          placeholder={`Search ${repos.length} repositories`}
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "ArrowDown") {
              e.preventDefault();
              setActive((a) => Math.min(a + 1, filtered.length - 1));
            } else if (e.key === "ArrowUp") {
              e.preventDefault();
              setActive((a) => Math.max(a - 1, 0));
            } else if (e.key === "Enter" && filtered[active]) {
              e.preventDefault();
              choose(filtered[active]);
            } else if (e.key === "Escape" && selected) {
              setOpen(false);
            }
          }}
          className="w-full bg-transparent py-3 text-sm outline-none placeholder:text-ink-faint"
        />
      </div>
      <ul id={listId} ref={listRef} role="listbox" className="mt-2 max-h-64 overflow-y-auto rounded-lg border border-paper/15">
        {filtered.length === 0 && <li className="p-4 text-sm text-paper/60">No repositories match “{query}”.</li>}
        {filtered.map((repo, i) => (
          <li
            key={repo.id}
            id={`${listId}-${repo.id}`}
            data-index={i}
            role="option"
            aria-selected={i === active}
            onMouseEnter={() => setActive(i)}
            onMouseDown={(e) => {
              e.preventDefault();
              choose(repo);
            }}
            className={cx(
              "cursor-pointer border-b border-paper/10 px-4 py-3 last:border-0",
              i === active ? "bg-paper/12" : "bg-transparent",
            )}
          >
            <div className="flex items-center justify-between gap-3">
              <span className="flex min-w-0 items-center gap-2 truncate text-sm font-semibold">
                {repo.private && <Lock className="h-3.5 w-3.5 shrink-0 text-seal-bright" />}
                {repo.full_name}
              </span>
              <span className="shrink-0 text-xs text-paper/50">{repo.language}</span>
            </div>
            {repo.updated_at && <p className="mt-0.5 text-xs text-paper/50">Updated {formatDate(repo.updated_at)}</p>}
          </li>
        ))}
      </ul>
    </div>
  );
}
