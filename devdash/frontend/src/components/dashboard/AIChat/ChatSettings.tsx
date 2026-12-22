// components/dashboard/AIChat/ChatSettings.tsx
import React, { useId, useState } from 'react';
import { Info, KeyRound } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { SavedApiKey } from '../../../services/chatSettings';
import { ChatModel } from '../../../types';

interface ChatSettingsProps {
  savedKey: SavedApiKey | null;
  onSaveKey: (newKey: SavedApiKey) => void;
  onRemoveKey: () => void;
  models: ChatModel[];
  model: string;
  onModelChange: (model: string) => void;
}

export const API_KEY_INFO =
  "Your API key is kept only in this browser. It isn't saved on DevDash's servers: " +
  "each message sends it over HTTPS to DevDash, which uses it for that one request to " +
  "Anthropic. Usage is billed to your Anthropic account.";

export const REMEMBER_KEY_INFO =
  "The key is kept until you close this tab or, if you tick \"Remember my key\", until you " +
  "log out or remove it. It is stored unencrypted, so other people using this browser, or " +
  "a malicious script on this page, could read it. Don't tick it on a shared computer.";

export const SPEND_LIMIT_INFO =
  "Safest option: use a separate key for DevDash, in its own Anthropic workspace with a " +
  "low spend limit.";

// Shows only the end of the key, so it can be recognised without being exposed.
const maskKey = (apiKey: string): string =>
  apiKey.length > 4 ? `••••${apiKey.slice(-4)}` : '••••';

export const ChatSettings: React.FC<ChatSettingsProps> = ({
  savedKey,
  onSaveKey,
  onRemoveKey,
  models,
  model,
  onModelChange,
}) => {
  const [draftKey, setDraftKey] = useState('');
  const [shouldRemember, setShouldRemember] = useState(false);
  const [showInfo, setShowInfo] = useState(false);
  const infoId = useId();
  const modelSelectId = useId();
  const keyInputId = useId();
  const selectedModel = models.find((option) => option.id === model);

  const handleSave = (e: React.FormEvent) => {
    e.preventDefault();
    if (!draftKey.trim()) return;
    onSaveKey({ apiKey: draftKey.trim(), isRemembered: shouldRemember });
    setDraftKey('');
    setShouldRemember(false);
  };

  return (
    // relative: the info bubble floats over the messages instead of pushing them down.
    <div className="relative border-b p-2 flex flex-col gap-2 flex-shrink-0 text-sm">
      <div className="flex items-center gap-2 min-w-0">
        <label htmlFor={modelSelectId} className="text-muted-foreground flex-shrink-0">
          Model
        </label>
        <select
          id={modelSelectId}
          value={model}
          onChange={(e) => onModelChange(e.target.value)}
          disabled={models.length === 0}
          title={selectedModel?.description}
          className="h-8 min-w-0 flex-1 rounded-md border border-input bg-background px-2 focus:outline-none focus:ring-2 focus:ring-blue-500 dark:bg-gray-800"
        >
          {models.map((option) => (
            <option key={option.id} value={option.id} title={option.description}>
              {option.label}
            </option>
          ))}
        </select>
        <Button
          type="button"
          variant="ghost"
          size="sm"
          className="h-8 w-8 p-0 flex-shrink-0"
          aria-label="What happens to my API key?"
          aria-expanded={showInfo}
          aria-controls={infoId}
          onClick={() => setShowInfo((shown) => !shown)}
        >
          <Info className="h-4 w-4" />
        </Button>
      </div>

      {savedKey ? (
        <div className="flex flex-wrap items-center gap-x-2">
          <span className="flex items-center gap-2 text-muted-foreground" title="Never saved on DevDash's servers">
            <KeyRound className="h-4 w-4 flex-shrink-0 text-green-600" aria-hidden="true" />
            <span>
              Key {maskKey(savedKey.apiKey)} ({savedKey.isRemembered ? 'remembered' : 'this tab only'})
            </span>
          </span>
          <Button
            type="button"
            variant="ghost"
            size="sm"
            className="h-8 ml-auto flex-shrink-0"
            onClick={onRemoveKey}
          >
            Remove key
          </Button>
        </div>
      ) : (
        <form onSubmit={handleSave} className="flex flex-col gap-2">
          <div className="flex items-center gap-2 min-w-0">
            <label htmlFor={keyInputId} className="sr-only">
              Anthropic API key
            </label>
            <Input
              id={keyInputId}
              type="password"
              autoComplete="off"
              spellCheck={false}
              placeholder="Paste your Anthropic API key"
              value={draftKey}
              onChange={(e) => setDraftKey(e.target.value)}
              className="h-8 min-w-0 flex-1"
            />
            <Button type="submit" size="sm" className="h-8 flex-shrink-0" disabled={!draftKey.trim()}>
              Save key
            </Button>
          </div>
          <label className="flex items-center gap-2 text-muted-foreground">
            <input
              type="checkbox"
              checked={shouldRemember}
              onChange={(e) => setShouldRemember(e.target.checked)}
            />
            Remember my key on this browser
          </label>
        </form>
      )}

      {showInfo && (
        <div
          id={infoId}
          role="note"
          className="absolute left-2 right-2 top-full z-10 mt-1 max-h-80 overflow-y-auto rounded-md border bg-background p-3 text-muted-foreground shadow-lg"
        >
          <p>{API_KEY_INFO}</p>
          <p className="mt-2">{REMEMBER_KEY_INFO}</p>
          <p className="mt-2">{SPEND_LIMIT_INFO}</p>
          <p className="mt-2">
            You can create a key in the{' '}
            <a
              href="https://console.anthropic.com/settings/keys"
              target="_blank"
              rel="noreferrer"
              className="text-blue-500 underline"
            >
              Anthropic Console
            </a>
            .
          </p>
          <Button
            type="button"
            variant="ghost"
            size="sm"
            className="mt-2 h-7"
            onClick={() => setShowInfo(false)}
          >
            Close
          </Button>
        </div>
      )}
    </div>
  );
};
