import { useEffect, useState } from 'react';
import type { TabInfo } from '../page-access';

export function useActiveTab(): TabInfo | null {
  const [tab, setTab] = useState<TabInfo | null>(null);

  useEffect(() => {
    let current = true;
    const update = async () => {
      const [active] = await chrome.tabs.query({ active: true, currentWindow: true });
      if (!current) return;
      setTab(
        active?.id === undefined
          ? null
          : { id: active.id, url: active.url ?? '', title: active.title ?? '' },
      );
    };
    const onUpdated = (_id: number, change: { url?: string; title?: string }) => {
      if (change.url !== undefined || change.title !== undefined) void update();
    };
    const onActivated = () => void update();
    void update();
    chrome.tabs.onActivated.addListener(onActivated);
    chrome.tabs.onUpdated.addListener(onUpdated);
    return () => {
      current = false;
      chrome.tabs.onActivated.removeListener(onActivated);
      chrome.tabs.onUpdated.removeListener(onUpdated);
    };
  }, []);

  return tab;
}
