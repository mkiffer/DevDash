/**
 * Keeps the user's Anthropic API key and chosen model in this browser.
 *
 * The key is never saved by the DevDash backend. It is sent with each chat
 * message, used for that one call to Anthropic, and then discarded. Keeping it
 * here means it survives a page reload; it is cleared when the user logs out,
 * presses "Remove key", or the app finds their session has ended, and on every
 * new login, so one user's key is never picked up by the next.
 *
 * Storage can throw in private windows or when site data is blocked. In that
 * case the key just isn't remembered, and the user has to paste it again after
 * a reload.
 */
const API_KEY_STORAGE_KEY = 'devdash.anthropicApiKey';
const MODEL_STORAGE_KEY = 'devdash.chatModel';

const read = (key: string): string | null => {
  try {
    return localStorage.getItem(key);
  } catch {
    return null;
  }
};

const write = (key: string, value: string): void => {
  try {
    localStorage.setItem(key, value);
  } catch {
    // See the note above: remembering the value is optional.
  }
};

const remove = (key: string): void => {
  try {
    localStorage.removeItem(key);
  } catch {
    // See the note above.
  }
};

export const loadApiKey = (): string => read(API_KEY_STORAGE_KEY) ?? '';
export const saveApiKey = (apiKey: string): void => write(API_KEY_STORAGE_KEY, apiKey.trim());
export const forgetApiKey = (): void => remove(API_KEY_STORAGE_KEY);

export const loadModel = (): string | null => read(MODEL_STORAGE_KEY);
export const saveModel = (model: string): void => write(MODEL_STORAGE_KEY, model);
