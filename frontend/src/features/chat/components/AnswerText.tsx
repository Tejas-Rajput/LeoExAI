import { isValidElement, type ReactNode } from 'react';
import Markdown, { type Components } from 'react-markdown';
import remarkGfm from 'remark-gfm';
import type { Citation } from '@/types/api';
import { Chart } from './Chart';

interface Props {
  content: string;
  citations: Citation[];
  openCitation: number | null;
  onCitation: (number: number) => void;
}

// Defined once, so a chart keeps its state when the answer around it is drawn again.
function Block({ children }: { children?: ReactNode }) {
  if (isValidElement<{ className?: string; children?: ReactNode }>(children)) {
    const { className, children: text } = children.props;
    if (className === 'language-chart') return <Chart text={String(text)} />;
  }
  return <pre>{children}</pre>;
}

/**
 * Shows an answer as safe text. HTML in the answer is not rendered, images are dropped and
 * links are not clickable, because a hostile page could use them to send data away.
 */
export function AnswerText({ content, citations, openCitation, onCitation }: Props) {
  const components: Components = {
    img: () => null,
    pre: Block,
    a: ({ href, children }) => {
      const number = Number(/^#cite-(\d+)$/.exec(href ?? '')?.[1]);
      if (citations.some((citation) => citation.number === number)) {
        return (
          <button
            className="mx-0.5 rounded-sm bg-mark px-1.5 text-xs font-semibold text-mark-ink"
            aria-label={`Quote ${number}`}
            aria-expanded={openCitation === number}
            onClick={() => onCitation(number)}
          >
            {number}
          </button>
        );
      }
      return <span title={href}>{children}</span>;
    },
  };
  return (
    <div className="answer">
      <Markdown remarkPlugins={[remarkGfm]} components={components}>
        {content}
      </Markdown>
    </div>
  );
}
