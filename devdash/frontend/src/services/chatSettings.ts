/**
 * Keeps the user's Anthropic API key and chosen model in this browser.
 *
 * The key is never saved by the DevDash backend. It is sent with each chat
 * message, used for that one call to Anthropic, and then discarded.
 *
 * The user chooses how long the browser keeps the key:
 *   - by default it goes in sessionStorage, which survives a page refresh and is
 *     normally cleared when the tab closes
 *   - with "Remember my key" ticked it goes in localStorage, so it is still there
 *     after the tab closes or the login expires
 *
 * Either way it is stored with the username it belongs to and is only ever
 * loaded for that user, so one user can't spend another's credit. Logging out or
 * pressing "Remove key" deletes it.
 *
 * Storage can throw in private windows or when site data is blocked. In that
 * case the key just isn't kept, and the user has to paste it again after a reload.
 */
const API_KEY_STORAGE_KEY = 'devdash.anthropicApiKey';
const MODEL_STORAGE_KEY = 'devdash.chatModel';

export interface SavedApiKey {
  apiKey: string;
  isRemembered: boolean;
}

interface StoredApiKey {
  username: string;
  apiKey: string;
}

// Passed as functions because merely reading window.localStorage can throw.
type GetStorage = () => Storage;
const tabStorage: GetStorage = () => sessionStorage;
const browserStorage: GetStorage = () => localStorage;

const read = (getStorage: GetStorage, key: string): string | null => {
  try {
    return getStorage().getItem(key);
  } catch {
    return null;
  }
};

const write = (getStorage: GetStorage, key: string, value: string): void => {
  try {
    getStorage().setItem(key, value);
  } catch {
    // See the note above: keeping the value is optional.
  }
};

const remove = (getStorage: GetStorage, key: string): void => {
  try {
    getStorage().removeItem(key);
  } catch {
    // See the note above.
  }
};

const readApiKeyOwnedBy = (getStorage: GetStorage, username: string): string | null => {
  try {
    const stored = JSON.parse(read(getStorage, API_KEY_STORAGE_KEY) ?? 'null') as StoredApiKey | null;
    return stored?.username === username && stored.apiKey ? stored.apiKey : null;
  } catch {
    // Not something this module wrote.
    return null;
  }
};

export const loadApiKey = (username: string): SavedApiKey | null => {
  const tabKey = readApiKeyOwnedBy(tabStorage, username);
  if (tabKey) return { apiKey: tabKey, isRemembered: false };

  const rememberedKey = readApiKeyOwnedBy(browserStorage, username);
  return rememberedKey ? { apiKey: rememberedKey, isRemembered: true } : null;
};

export const forgetApiKey = (): void => {
  remove(tabStorage, API_KEY_STORAGE_KEY);
  remove(browserStorage, API_KEY_STORAGE_KEY);
};

export const saveApiKey = (username: string, { apiKey, isRemembered }: SavedApiKey): void => {
  // Clear both first, so an older key can't linger in the other storage.
  forgetApiKey();
  const stored: StoredApiKey = { username, apiKey };
  write(isRemembered ? browserStorage : tabStorage, API_KEY_STORAGE_KEY, JSON.stringify(stored));
};

/** Deletes any stored key that doesn't belong to the user who is now logged in. */
export const forgetOtherUsersApiKey = (username: string): void => {
  for (const getStorage of [tabStorage, browserStorage]) {
    if (!readApiKeyOwnedBy(getStorage, username)) remove(getStorage, API_KEY_STORAGE_KEY);
  }
};

export const loadModel = (): string | null => read(browserStorage, MODEL_STORAGE_KEY);
export const saveModel = (model: string): void => write(browserStorage, MODEL_STORAGE_KEY, model);
