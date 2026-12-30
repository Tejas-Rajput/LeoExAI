import { useEffect, useRef, useState } from 'react';
import { Icon } from '@/components/ui/Icon';
import { Logo } from '@/components/ui/Logo';
import { accountApi } from '@/features/auth/api';
import { PageBar } from '@/features/page/components/PageBar';
import { useActiveTab } from '@/features/page/hooks/useActiveTab';
import { isReadableUrl, samePage } from '@/features/page/page-access';
import { clearPages } from '@/features/page/page-store';
import type { User } from '@/types/api';
import { useChat } from '../hooks/useChat';
import { ChatList } from './ChatList';
import { Composer } from './Composer';
import { MessageView } from './MessageView';
import { TokenMeter } from './TokenMeter';

export function ChatScreen({ user }: { user: User }) {
  const tab = useActiveTab();
  const session = useChat(tab);
  const { chat, snapshot, draft, pendingText, problem, busy } = session;
  const [text, setText] = useState('');
  const [listOpen, setListOpen] = useState(false);
  const scroller = useRef<HTMLDivElement>(null);
  const following = useRef(true);

  const messages = chat?.messages ?? [];
  const last = messages.at(-1);
  const onChatPage = Boolean(tab && chat && samePage(tab.url, chat.page_url));
  const readable = Boolean(tab && isReadableUrl(tab.url));
  const canAsk = chat ? Boolean(snapshot) || onChatPage : readable;

  useEffect(() => {
    if (following.current && scroller.current) {
      scroller.current.scrollTop = scroller.current.scrollHeight;
    }
  }, [chat?.messages, draft, pendingText]);

  const run = async (action: 'ask' | 'summarize' | 'retry') => {
    following.current = true;
    const question = text.trim();
    if (action === 'ask') setText('');
    const sent = await session.ask(action, action === 'ask' ? question : '');
    if (!sent && action === 'ask') setText((now) => now || question);
  };

  const startNew = () => {
    session.newChat();
    setListOpen(false);
  };

  // A new chat is named after its page, and the page bar already shows that name.
  const renamed = chat && !chat.page_title.startsWith(chat.title);

  return (
    <div className="relative flex h-full flex-col">
      <header className="flex items-center gap-1 px-2 py-1.5">
        <button className="btn-icon" onClick={() => setListOpen(true)} aria-label="Your chats">
          <Icon name="menu" />
        </button>
        <h1 className="min-w-0 flex-1">
          <Logo compact className="-my-1.5 w-full max-w-52" />
        </h1>
        <button className="btn-icon" onClick={startNew} aria-label="New chat" disabled={!chat}>
          <Icon name="plus" />
        </button>
      </header>

      {renamed && (
        <h2 className="truncate px-3 pb-2 font-semibold" title={chat.title}>
          {chat.title}
        </h2>
      )}

      {(chat || readable) && (
        <PageBar
          title={chat?.page_title ?? tab?.title ?? ''}
          url={chat?.page_url ?? tab?.url ?? ''}
          snapshot={snapshot}
          canRefresh={onChatPage}
          busy={busy}
          onRefresh={session.refreshPage}
        />
      )}

      {chat && tab && !onChatPage && (
        <div className="flex items-center gap-2 border-b border-line px-3 py-2 text-xs">
          <p className="min-w-0 flex-1 text-faint">
            {snapshot
              ? 'This chat is about a different page than the one you are on.'
              : 'Open this chat’s page to go on. Its text isn’t saved in this browser.'}
          </p>
          <button
            className="btn shrink-0 px-2 py-1"
            onClick={() =>
              snapshot ? startNew() : void chrome.tabs.create({ url: chat.page_url })
            }
          >
            {snapshot ? 'Ask about this page' : 'Open page'}
          </button>
        </div>
      )}

      <div
        ref={scroller}
        className="flex-1 overflow-y-auto"
        onScroll={(event) => {
          const box = event.currentTarget;
          following.current = box.scrollHeight - box.scrollTop - box.clientHeight < 60;
        }}
      >
        {messages.length === 0 && !busy && (
          <div className="flex flex-col items-start gap-3 p-4">
            {canAsk ? (
              <>
                <p className="text-faint">
                  Get the main points, or type a question below. LeoExAI reads this page when you
                  do.
                </p>
                <button className="btn-primary" onClick={() => run('summarize')}>
                  Summarize this page
                </button>
              </>
            ) : (
              <p className="text-faint">
                LeoExAI can’t read this tab. Open a website to summarize it or ask about it.
              </p>
            )}
          </div>
        )}
        <ol role="log" aria-label="Messages" className="flex flex-col gap-5 p-4">
          {messages.map((message) => (
            <MessageView
              key={message.id}
              message={message}
              onShowQuote={session.findQuote}
              onRetry={
                message === last && message.role === 'assistant' && !busy && canAsk
                  ? () => run('retry')
                  : undefined
              }
            />
          ))}
          {pendingText && (
            <MessageView
              message={{
                role: 'user',
                content: pendingText,
                citations: [],
                status: 'complete',
                notice: null,
                model: null,
              }}
              onShowQuote={session.findQuote}
            />
          )}
          {draft && (
            <MessageView
              message={{
                role: 'assistant',
                content: draft.content,
                citations: draft.citations,
                status: 'complete',
                notice: null,
                model: null,
              }}
              writing
              progress={draft.progress}
              onShowQuote={session.findQuote}
            />
          )}
        </ol>
      </div>

      {problem && (
        <p role="alert" className="mx-3 rounded-md border border-alert px-3 py-2 text-alert">
          {problem}
        </p>
      )}
      {chat && <TokenMeter used={chat.tokens_used} limit={chat.token_limit} onNewChat={startNew} />}
      <Composer
        value={text}
        onChange={setText}
        onSend={() => run('ask')}
        onStop={session.stop}
        busy={busy}
        disabled={!canAsk}
      />

      {listOpen && (
        <ChatList
          user={user}
          currentId={chat?.id}
          onOpen={(found) => {
            setListOpen(false);
            if (found.id !== chat?.id) void session.openChat(found.id);
          }}
          onRenamed={(found) => session.renamed(found.id, found.title)}
          onDelete={session.deleteChat}
          onSignOut={async () => {
            session.newChat();
            await clearPages();
            await accountApi.signOut();
          }}
          onDeleteAccount={async () => {
            session.newChat();
            await accountApi.deleteAccount();
            await clearPages();
            await accountApi.signOut();
          }}
          onClose={() => setListOpen(false)}
        />
      )}
    </div>
  );
}
