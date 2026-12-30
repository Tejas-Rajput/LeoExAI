import { type KeyboardEvent, useLayoutEffect, useRef } from 'react';
import { Icon } from '@/components/ui/Icon';

interface Props {
  value: string;
  onChange: (value: string) => void;
  onSend: () => void;
  onStop: () => void;
  busy: boolean;
  disabled: boolean;
}

export function Composer({ value, onChange, onSend, onStop, busy, disabled }: Props) {
  const box = useRef<HTMLTextAreaElement>(null);
  useLayoutEffect(() => {
    if (!box.current) return;
    box.current.style.height = 'auto';
    box.current.style.height = `${Math.min(box.current.scrollHeight, 160)}px`;
  }, [value]);

  const onKeyDown = (event: KeyboardEvent) => {
    // isComposing: Enter also confirms a word in Japanese, Hindi and other input methods.
    if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault();
      if (!busy && !disabled && value.trim()) onSend();
    }
  };

  return (
    <form
      className="m-3 mt-2 flex items-end gap-2 rounded-lg border border-line p-1.5 focus-within:border-accent"
      onSubmit={(event) => {
        event.preventDefault();
        onSend();
      }}
    >
      <textarea
        ref={box}
        rows={1}
        maxLength={8000}
        value={value}
        onChange={(event) => onChange(event.target.value)}
        onKeyDown={onKeyDown}
        disabled={disabled}
        aria-label="Question about this page"
        placeholder="Ask about this page"
        className="min-w-0 flex-1 resize-none bg-transparent px-1.5 py-1.5 outline-none placeholder:text-faint"
      />
      {busy ? (
        <button
          type="button"
          className="btn-primary grid size-8 place-items-center p-0"
          onClick={onStop}
          aria-label="Stop"
        >
          <Icon name="stop" />
        </button>
      ) : (
        <button
          className="btn-primary grid size-8 place-items-center p-0"
          disabled={disabled || !value.trim()}
          aria-label="Send"
        >
          <Icon name="send" />
        </button>
      )}
    </form>
  );
}
