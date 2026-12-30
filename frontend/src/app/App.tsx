import { useEffect, useState } from 'react';
import { accountApi } from '@/features/auth/api';
import { SignIn } from '@/features/auth/components/SignIn';
import { ChatScreen } from '@/features/chat/components/ChatScreen';
import { hasTokens, onSignedOut, SignedOut } from '@/lib/tokens';
import type { User } from '@/types/api';

type State =
  | { screen: 'loading' }
  | { screen: 'sign-in' }
  | { screen: 'problem'; message: string }
  | { screen: 'chat'; user: User };

async function firstScreen(): Promise<State> {
  try {
    if (!(await hasTokens())) return { screen: 'sign-in' };
    return { screen: 'chat', user: await accountApi.me() };
  } catch (error) {
    if (error instanceof SignedOut) return { screen: 'sign-in' };
    return { screen: 'problem', message: (error as Error).message };
  }
}

export function App() {
  const [state, setState] = useState<State>({ screen: 'loading' });
  const load = () => firstScreen().then(setState);

  useEffect(() => {
    void firstScreen().then(setState);
    return onSignedOut(() => setState({ screen: 'sign-in' }));
  }, []);

  switch (state.screen) {
    case 'loading':
      return null;
    case 'sign-in':
      return <SignIn onDone={load} />;
    case 'problem':
      return (
        <main className="flex h-full flex-col items-start justify-center gap-3 p-6">
          <p role="alert">{state.message}</p>
          <button className="btn" onClick={load}>
            Try again
          </button>
        </main>
      );
    case 'chat':
      return <ChatScreen key={state.user.id} user={state.user} />;
  }
}
