export default defineBackground(() => {
  // The page reader runs inside web pages. It must never be able to read sign-in tokens.
  void chrome.storage.local.setAccessLevel({ accessLevel: 'TRUSTED_CONTEXTS' });

  // Opening the panel from the icon click (and not with openPanelOnActionClick) also lets
  // LeoExAI read that tab without a permission prompt.
  void chrome.sidePanel.setPanelBehavior({ openPanelOnActionClick: false });
  chrome.action.onClicked.addListener((tab) => {
    void chrome.sidePanel.open({ windowId: tab.windowId });
  });
});
