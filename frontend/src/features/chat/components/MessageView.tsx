import { useState } from 'react';
import type { Citation, Message } from '@/types/api';
import { AnswerText } from './AnswerText';

interface Props {
  message: Pick<Message, 'role' | 'content' | 'citations' | 'status' | 'notice' | 'model'>;
  writing?: boolean;
  progress?: string;
  onRetry?: () => void;
  onShowQuote: (citation: Citation) => Promise<string | null>;
}

export function MessageView({ message, writing, progress, onRetry, onShowQuote }: Props) {
  const [open, setOpen] = useState<number | null>(null);
  const [quoteProblem, setQuoteProblem] = useState<string | null>(null);

  if (message.role === 'user') {
    return (
      <li className="ml-8 self-end rounded-lg bg-tint px-3 py-2 wrap-anywhere whitespace-pre-wrap">
        {message.content}
      </li>
    );
  }

  const quote = message.citations.find((citation) => citation.number === open);
  return (
    <li className="flex flex-col gap-2" aria-busy={writing}>
      <AnswerText
        content={message.content}
        citations={message.citations}
        openCitation={open}
        onCitation={(number) => {
          setQuoteProblem(null);
          setOpen(open === number ? null : number);
        }}
      />
      {writing && (
        <p className="animate-pulse text-faint">
          {progress || (message.content ? 'Writing…' : 'Reading the page…')}
        </p>
      )}
      {quote && (
        <figure className="rounded-md border border-line p-3">
          <blockquote className="leading-relaxed">
            <span className="rounded-sm bg-mark box-decoration-clone px-1 text-mark-ink">
              {quote.quote}
            </span>
          </blockquote>
          <figcaption className="mt-2 flex items-center gap-2 text-xs text-faint">
            <button
              className="btn px-2 py-1 text-ink"
              onClick={async () => setQuoteProblem(await onShowQuote(quote))}
            >
              Show on page
            </button>
            <span role="status">{quoteProblem}</span>
          </figcaption>
        </figure>
      )}
      {message.status === 'stopped' && (
        <p className="text-xs text-faint">You stopped this answer.</p>
      )}
      {message.notice && (
        <p className={`text-xs ${message.status === 'failed' ? 'text-alert' : 'text-faint'}`}>
          {message.notice}
        </p>
      )}
      {onRetry && (
        <button className="btn self-start px-2 py-1 text-xs" onClick={onRetry}>
          Retry
        </button>
      )}
    </li>
  );
}
