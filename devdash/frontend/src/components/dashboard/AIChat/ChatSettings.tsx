// components/dashboard/AIChat/ChatSettings.tsx
import React, { useId, useState } from 'react';
import { Info, KeyRound } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { ChatModel } from '../../../types';

interface ChatSettingsProps {
  apiKey: string;
  onSaveKey: (apiKey: string) => void;
  onRemoveKey: () => void;
  models: ChatModel[];
  model: string;
  onModelChange: (model: string) => void;
}

export const API_KEY_INFO =
  "Your API key is kept only in this browser. It isn't saved on DevDash's servers. " +
  "Each time you send a message, the key goes over HTTPS to the DevDash backend, " +
  "which uses it for that one request to Anthropic and then discards it. It is never " +
  "stored or logged. Usage is billed to your Anthropic account. Logging out or " +
  "pressing \"Remove key\" deletes it from this browser, and you'll need to add it " +
  "again after your login expires. Anyone who can use this " +
  "browser profile could read it, so remove it on shared computers.";

// Shows only the end of the key, so it can be recognised without being exposed.
const maskKey = (apiKey: string): string =>
  apiKey.length > 4 ? `••••${apiKey.slice(-4)}` : '••••';

export const ChatSettings: React.FC<ChatSettingsProps> = ({
  apiKey,
  onSaveKey,
  onRemoveKey,
  models,
  model,
  onModelChange,
}) => {
  const [draftKey, setDraftKey] = useState('');
  const [showInfo, setShowInfo] = useState(false);
  const infoId = useId();
  const modelSelectId = useId();
  const keyInputId = useId();
  const selectedModel = models.find((option) => option.id === model);

  const handleSave = (e: React.FormEvent) => {
    e.preventDefault();
    if (!draftKey.trim()) return;
    onSaveKey(draftKey.trim());
    setDraftKey('');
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

      {apiKey ? (
        <div className="flex items-center gap-2 min-w-0">
          <KeyRound className="h-4 w-4 flex-shrink-0 text-green-600" aria-hidden="true" />
          <span className="truncate text-muted-foreground" title="Saved in this browser only">
            Key {maskKey(apiKey)}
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
        <form onSubmit={handleSave} className="flex items-center gap-2 min-w-0">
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
        </form>
      )}

      {showInfo && (
        <div
          id={infoId}
          role="note"
          className="absolute left-2 right-2 top-full z-10 mt-1 rounded-md border bg-background p-3 text-muted-foreground shadow-lg"
        >
          <p>{API_KEY_INFO}</p>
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
