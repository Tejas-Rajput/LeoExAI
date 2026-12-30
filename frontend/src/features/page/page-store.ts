import { type DBSchema, type IDBPDatabase, openDB } from 'idb';
import type { ExtractedPage } from './extract-page';

export interface Snapshot extends ExtractedPage {
  chatId: string;
  capturedAt: number;
}

interface Pages extends DBSchema {
  pages: { key: string; value: Snapshot };
}

let database: Promise<IDBPDatabase<Pages>> | undefined;

function open(): Promise<IDBPDatabase<Pages>> {
  database ??= openDB<Pages>('leoex', 1, {
    upgrade: (db) => {
      db.createObjectStore('pages', { keyPath: 'chatId' });
    },
  });
  return database;
}

export async function savePage(chatId: string, page: ExtractedPage): Promise<Snapshot> {
  const snapshot = { ...page, chatId, capturedAt: Date.now() };
  await (await open()).put('pages', snapshot);
  return snapshot;
}

export async function loadPage(chatId: string): Promise<Snapshot | null> {
  return (await (await open()).get('pages', chatId)) ?? null;
}

export async function deletePage(chatId: string): Promise<void> {
  await (await open()).delete('pages', chatId);
}

export async function clearPages(): Promise<void> {
  await (await open()).clear('pages');
}
