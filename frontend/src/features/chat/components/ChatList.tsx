import { useEffect, useState } from 'react';
import { Icon } from '@/components/ui/Icon';
import { ThemeSwitch } from '@/components/ui/ThemeSwitch';
import { siteName } from '@/features/page/page-access';
import type { Chat, User } from '@/types/api';
import { chatApi } from '../api';

interface Props {
  user: User;
  currentId: string | undefined;
  onOpen: (chat: Chat) => void;
  onRenamed: (chat: Chat) => void;
  onDelete: (id: string) => Promise<void>;
  onSignOut: () => void;
  onDeleteAccount: () => Promise<void>;
  onClose: () => void;
}

export function ChatList(props: Props) {
  const { user, currentId, onOpen, onRenamed, onDelete, onClose } = props;
  const [query, setQuery] = useState('');
  const [chats, setChats] = useState<Chat[] | null>(null);
  const [editing, setEditing] = useState<{ id: string; title: string } | null>(null);
  const [deleting, setDeleting] = useState<string | null>(null);
  const [problem, setProblem] = useState('');

  useEffect(() => {
    let current = true;
    const timer = setTimeout(
      () =>
        chatApi
          .list(query)
          .then((found) => current && setChats(found))
          .catch((error: Error) => current && setProblem(error.message)),
      query ? 200 : 0,
    );
    return () => {
      current = false;
      clearTimeout(timer);
    };
  }, [query]);

  const attempt = async (work: () => Promise<void>) => {
    setProblem('');
    try {
      await work();
    } catch (error) {
      setProblem((error as Error).message);
    }
  };

  const rename = () =>
    attempt(async () => {
      if (!editing) return;
      const title = editing.title.trim();
      setEditing(null);
      if (!title) return;
      const renamed = await chatApi.rename(editing.id, title);
      setChats((all) => all?.map((chat) => (chat.id === renamed.id ? renamed : chat)) ?? null);
      onRenamed(renamed);
    });

  const remove = (id: string) =>
    attempt(async () => {
      setDeleting(null);
      await onDelete(id);
      setChats((all) => all?.filter((chat) => chat.id !== id) ?? null);
    });

  return (
    <div
      role="dialog"
      aria-label="Your chats"
      className="absolute inset-0 z-10 flex flex-col bg-paper"
      onKeyDown={(event) => event.key === 'Escape' && !editing && onClose()}
    >
      <div className="flex items-center gap-2 border-b border-line p-2">
        <input
          type="search"
          autoFocus
          value={query}
          onChange={(event) => setQuery(event.target.value)}
          aria-label="Search chats"
          placeholder="Search chats"
          className="min-w-0 flex-1 rounded-md bg-tint px-3 py-1.5 placeholder:text-faint"
        />
        <button className="btn-icon" onClick={onClose} aria-label="Close">
          <Icon name="close" />
        </button>
      </div>
      {problem && (
        <p role="alert" className="px-3 pt-2 text-alert">
          {problem}
        </p>
      )}
      <ul className="flex-1 overflow-y-auto p-2">
        {chats?.length === 0 && (
          <li className="p-3 text-faint">
            {query ? 'No chats match your search.' : 'Your chats will appear here.'}
          </li>
        )}
        {chats?.map((chat) => (
          <li
            key={chat.id}
            className={`flex items-center gap-1 rounded-md pr-1 hover:bg-tint ${chat.id === currentId ? 'bg-tint' : ''}`}
          >
            {editing?.id === chat.id ? (
              <input
                autoFocus
                value={editing.title}
                maxLength={200}
                aria-label="Chat name"
                onChange={(event) => setEditing({ id: chat.id, title: event.target.value })}
                onBlur={rename}
                onKeyDown={(event) => {
                  if (event.key === 'Enter') void rename();
                  if (event.key === 'Escape') {
                    event.stopPropagation();
                    setEditing(null);
                  }
                }}
                className="m-1 min-w-0 flex-1 rounded border border-line bg-paper px-2 py-1.5"
              />
            ) : (
              <button className="min-w-0 flex-1 px-2 py-2 text-left" onClick={() => onOpen(chat)}>
                <span className="block truncate font-medium">{chat.title}</span>
                <span className="block truncate text-xs text-faint">
                  {siteName(chat.page_url)} · {new Date(chat.updated_at).toLocaleDateString()}
                </span>
              </button>
            )}
            {deleting === chat.id ? (
              <button className="btn px-2 py-1 text-xs text-alert" onClick={() => remove(chat.id)}>
                Delete chat
              </button>
            ) : (
              editing?.id !== chat.id && (
                <>
                  <button
                    className="btn-icon"
                    aria-label={`Rename ${chat.title}`}
                    onClick={() => setEditing({ id: chat.id, title: chat.title })}
                  >
                    <Icon name="edit" />
                  </button>
                  <button
                    className="btn-icon"
                    aria-label={`Delete ${chat.title}`}
                    onClick={() => setDeleting(chat.id)}
                  >
                    <Icon name="trash" />
                  </button>
                </>
              )
            )}
          </li>
        ))}
      </ul>
      <footer className="border-t border-line p-3 text-xs">
        <p className="truncate text-faint">{user.email}</p>
        <div className="mt-2 flex flex-wrap gap-2">
          <ThemeSwitch />
          <button className="btn px-2 py-1" onClick={props.onSignOut}>
            Sign out
          </button>
          {deleting === 'account' ? (
            <button
              className="btn px-2 py-1 text-alert"
              onClick={() => attempt(props.onDeleteAccount)}
            >
              Delete my account and all chats
            </button>
          ) : (
            <button className="btn px-2 py-1" onClick={() => setDeleting('account')}>
              Delete account
            </button>
          )}
        </div>
      </footer>
    </div>
  );
}
