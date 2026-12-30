import { useState } from 'react';
import { Logo } from '@/components/ui/Logo';
import { signIn } from '../sign-in';

export function SignIn({ onDone }: { onDone: () => void }) {
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState('');

  const start = async () => {
    setBusy(true);
    setProblem('');
    try {
      await signIn();
      onDone();
    } catch (error) {
      setProblem(error instanceof Error ? error.message : 'Sign-in failed. Try again.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <main className="mx-auto flex h-full max-w-sm flex-col justify-center gap-5 p-6">
      <Logo className="mb-3 w-full max-w-96" />
      <h1 className="text-2xl leading-snug font-semibold text-balance">
        Ask the page.{' '}
        <span className="rounded-sm bg-mark box-decoration-clone px-1 text-mark-ink">
          See where it says so.
        </span>
      </h1>
      <p className="text-faint">
        LeoExAI summarizes the page you are on and answers questions about it, with the passages its
        answers come from.
      </p>
      <button className="btn-primary py-2.5" onClick={start} disabled={busy}>
        {busy ? 'Waiting for Google…' : 'Sign in with Google'}
      </button>
      {problem && (
        <p role="alert" className="text-alert">
          {problem}
        </p>
      )}
      <section className="border-t border-line pt-4 text-xs leading-relaxed text-faint">
        <h2 className="font-semibold text-ink">What LeoExAI does with a page</h2>
        <p className="mt-1">
          It reads a page only when you ask about it. The page’s text goes to the LeoExAI server and
          then to Google Gemini, or to Mistral as a backup, to write the answer. The server keeps
          your chats and the quoted passages, not the page itself.
        </p>
      </section>
    </main>
  );
}
