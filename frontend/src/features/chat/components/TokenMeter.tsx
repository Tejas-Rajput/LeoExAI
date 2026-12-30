interface Props {
  used: number;
  limit: number;
  onNewChat: () => void;
}

export function TokenMeter({ used, limit, onNewChat }: Props) {
  const share = Math.min(1, used / limit);
  const left = Math.max(0, limit - used);
  return (
    <div className="px-3 pt-2 text-xs text-faint">
      <div
        role="meter"
        aria-label="Tokens used in this chat"
        aria-valuemin={0}
        aria-valuemax={limit}
        aria-valuenow={Math.min(used, limit)}
        className="h-1 overflow-hidden rounded-full bg-line"
      >
        <div
          className={`h-full ${share >= 0.8 ? 'bg-alert' : 'bg-accent'}`}
          style={{ width: `${share * 100}%` }}
        />
      </div>
      <p className="mt-1 flex justify-between tabular-nums">
        <span>{used.toLocaleString()} tokens used</span>
        <span>{left.toLocaleString()} left</span>
      </p>
      {share >= 0.8 && (
        <p className="mt-1 text-alert" role="status">
          {share >= 1 ? 'This chat has used all its tokens.' : 'This chat is almost out of tokens.'}{' '}
          <button className="underline" onClick={onNewChat}>
            Start a new chat
          </button>
        </p>
      )}
    </div>
  );
}
