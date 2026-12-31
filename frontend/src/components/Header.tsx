import type { GitHubUser } from "../types";
import { GitHubMark } from "./icons";

interface Props {
  user: GitHubUser | null;
  onDisconnect: () => void;
  onOpenRecords: () => void;
  disconnecting: boolean;
}

export function Header({ user, onDisconnect, onOpenRecords, disconnecting }: Props) {
  return (
    <header className="border-b border-rule">
      <div className="mx-auto flex max-w-6xl items-center justify-between gap-4 px-5 py-4 sm:px-8">
        <a href="/" className="group flex items-baseline gap-3" aria-label="Yatranjna home">
          <span className="text-[1.6rem] font-black leading-none tracking-[0.22em] text-ink">Yatranjna</span>
          <span className="hidden text-sm text-ink-soft sm:inline">Proof of work, on your terms</span>
        </a>

        <div className="flex items-center gap-2 sm:gap-4">
          <button
            type="button"
            onClick={onOpenRecords}
            className="rounded-md px-3 py-2 text-sm font-semibold text-ink-soft transition-colors hover:bg-paper-deep hover:text-ink"
          >
            Verified records
          </button>

          {user?.authenticated ? (
            <div className="flex items-center gap-2 rounded-full border border-rule bg-white/70 py-1 pl-1 pr-1.5">
              {user.avatar_url && (
                <img src={user.avatar_url} alt="" className="h-7 w-7 rounded-full" referrerPolicy="no-referrer" />
              )}
              <span className="max-w-[9rem] truncate text-sm font-semibold">{user.username}</span>
              <button
                type="button"
                onClick={onDisconnect}
                disabled={disconnecting}
                className="rounded-full px-2.5 py-1 text-xs font-semibold text-ink-soft transition-colors hover:bg-wax-soft hover:text-wax disabled:opacity-50"
              >
                {disconnecting ? "Disconnecting…" : "Disconnect"}
              </button>
            </div>
          ) : (
            <span className="flex items-center gap-2 text-sm text-ink-faint">
              <GitHubMark className="h-4 w-4" />
              <span className="hidden sm:inline">GitHub not connected</span>
            </span>
          )}
        </div>
      </div>
    </header>
  );
}
