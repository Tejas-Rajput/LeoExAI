import { Icon } from '@/components/ui/Icon';
import { siteName } from '../page-access';
import type { Snapshot } from '../page-store';

interface Props {
  title: string;
  url: string;
  snapshot: Snapshot | null;
  canRefresh: boolean;
  busy: boolean;
  onRefresh: () => void;
}

export function PageBar({ title, url, snapshot, canRefresh, busy, onRefresh }: Props) {
  const taken =
    snapshot &&
    new Date(snapshot.capturedAt).toLocaleString([], { dateStyle: 'medium', timeStyle: 'short' });
  return (
    <section aria-label="Page" className="border-b border-line bg-tint px-3 py-2">
      <div className="flex items-center gap-2">
        <div className="min-w-0 flex-1">
          <p className="truncate font-medium" title={title}>
            {title || siteName(url)}
          </p>
          <p className="truncate text-xs text-faint">
            {siteName(url)}
            {taken && ` · read ${taken}`}
          </p>
        </div>
        {snapshot && (
          <button
            className="btn-icon"
            onClick={onRefresh}
            disabled={!canRefresh || busy}
            aria-label="Read the page again"
            title={
              canRefresh ? 'Read the page again' : 'Open this page in the tab to read it again'
            }
          >
            <Icon name="refresh" />
          </button>
        )}
      </div>
      {snapshot?.truncated && (
        <p className="mt-1 text-xs text-faint">
          This page is very long. LeoExAI read the first part.
        </p>
      )}
      {snapshot?.mayLoadMore && !snapshot.truncated && (
        <p className="mt-1 text-xs text-faint">
          LeoExAI read what was loaded. If more appears as you scroll, read the page again.
        </p>
      )}
    </section>
  );
}
