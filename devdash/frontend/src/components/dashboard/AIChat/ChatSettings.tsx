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
  "pressing \"Remove key\" deletes it from this browser. Anyone who can use this " +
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

  const handleSave = (e: React.FormEvent) => {
    e.preventDefault();
    if (!draftKey.trim()) return;
    onSaveKey(draftKey.trim());
    setDraftKey('');
  };

  return (
    <div className="border-b p-2 flex flex-col gap-2 flex-shrink-0 text-sm">
      <div className="flex flex-wrap items-center gap-2">
        <label htmlFor={modelSelectId} className="text-muted-foreground">
          Model
        </label>
        <select
          id={modelSelectId}
          value={model}
          onChange={(e) => onModelChange(e.target.value)}
          disabled={models.length === 0}
          className="h-8 rounded-md border border-input bg-background px-2 focus:outline-none focus:ring-2 focus:ring-blue-500 dark:bg-gray-800"
        >
          {models.map((option) => (
            <option key={option.id} value={option.id}>
              {option.label} · {option.description}
            </option>
          ))}
        </select>

        <div className="flex-1" />

        {apiKey ? (
          <div className="flex items-center gap-2">
            <KeyRound className="h-4 w-4 text-green-600" aria-hidden="true" />
            <span>API key saved in this browser ({maskKey(apiKey)})</span>
            <Button type="button" variant="ghost" size="sm" onClick={onRemoveKey}>
              Remove key
            </Button>
          </div>
        ) : (
          <form onSubmit={handleSave} className="flex items-center gap-2">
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
              className="h-8 w-64"
            />
            <Button type="submit" size="sm" disabled={!draftKey.trim()}>
              Save key
            </Button>
          </form>
        )}

        <Button
          type="button"
          variant="ghost"
          size="sm"
          aria-label="What happens to my API key?"
          aria-expanded={showInfo}
          aria-controls={infoId}
          onClick={() => setShowInfo((shown) => !shown)}
        >
          <Info className="h-4 w-4" />
        </Button>
      </div>

      {showInfo && (
        <div
          id={infoId}
          role="note"
          className="rounded-md border bg-muted p-3 text-muted-foreground"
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
        </div>
      )}
    </div>
  );
};
