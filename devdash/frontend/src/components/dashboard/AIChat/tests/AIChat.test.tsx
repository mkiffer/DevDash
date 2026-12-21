/**
 * Tests for: AIChat's request behaviour after sending a message.
 * Mocked: the chat service. Child components are real so the send path is exercised.
 */
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { chatService } from '@/services/aiChatService';
import { AIChat } from '../index';

vi.mock('@/services/aiChatService', () => ({
  chatService: {
    listSessions: vi.fn(),
    getSession: vi.fn(),
    sendMessageToSession: vi.fn(),
    listModels: vi.fn(),
    createSession: vi.fn(),
    deleteSession: vi.fn(),
  },
}));

vi.mock('@/contexts/auth-context', () => ({
  useAuth: () => ({ user: { username: 'casey', email: 'casey@example.com' } }),
}));

const createInMemoryStorage = () => {
  const storedValues = new Map<string, string>();
  return {
    getItem: (key: string) => storedValues.get(key) ?? null,
    setItem: (key: string, value: string) => void storedValues.set(key, value),
    removeItem: (key: string) => void storedValues.delete(key),
  };
};

const USER_KEY = 'sk-ant-user-key-1234';
const API_KEY_STORAGE_KEY = 'devdash.anthropicApiKey';
const storedKey = (apiKey: string, username = 'casey') => JSON.stringify({ username, apiKey });

beforeEach(() => {
  vi.clearAllMocks();
  vi.stubGlobal('localStorage', createInMemoryStorage());
  vi.stubGlobal('sessionStorage', createInMemoryStorage());
  localStorage.setItem(API_KEY_STORAGE_KEY, storedKey(USER_KEY));
  vi.mocked(chatService.listModels).mockResolvedValue({
    data: {
      models: [
        { id: 'claude-haiku-5-5', label: 'Claude Haiku 5.5', description: 'Fastest and cheapest' },
        { id: 'claude-sonnet-5-5', label: 'Claude Sonnet 5.5', description: 'Balanced' },
      ],
      default: 'claude-sonnet-5-5',
    },
    status: 200,
  } as never);
  window.HTMLElement.prototype.scrollIntoView = vi.fn();
  vi.mocked(chatService.listSessions).mockResolvedValue({
    data: { sessions: [{
      id: 'session-1', user_id: 1, created_at: new Date(), updated_at: new Date(), preview: 'New Conversation',
    }] },
    status: 200,
  } as never);
  vi.mocked(chatService.getSession).mockResolvedValue({
    data: { session: { messages: [] } }, status: 200,
  } as never);
  vi.mocked(chatService.sendMessageToSession).mockResolvedValue({
    data: {
      user_message: { id: 1, role: 'user', content: 'Hello there', timestamp: new Date() },
      ai_response: { id: 2, role: 'assistant', content: 'Hi back', timestamp: new Date() },
    },
    status: 200,
  } as never);
});

describe('AIChat', () => {
  it('updates the session preview after sending without reloading the session list', async () => {
    render(<AIChat />);
    await waitFor(() => expect(chatService.getSession).toHaveBeenCalled());
    const messageInput = screen.getByPlaceholderText('Type your message...');
    await waitFor(() => expect(messageInput).toBeEnabled());

    fireEvent.change(messageInput, { target: { value: 'Hello there' } });
    fireEvent.keyDown(messageInput, { key: 'Enter' });

    await screen.findByText('Hi back');
    expect(await screen.findByText('Hello there...')).toBeInTheDocument();
    // Only the initial load: a reload here would add about 2 s after each message.
    expect(chatService.listSessions).toHaveBeenCalledTimes(1);
  });
});

describe('AIChat with the user\'s own API key', () => {
  const waitForChatToLoad = async () => {
    await waitFor(() => expect(chatService.getSession).toHaveBeenCalled());
    await waitFor(() => expect(screen.getByLabelText('Model')).toHaveValue('claude-sonnet-5-5'));
  };

  it('sends the saved key and the chosen model with each message', async () => {
    render(<AIChat />);
    await waitForChatToLoad();

    fireEvent.change(screen.getByLabelText('Model'), { target: { value: 'claude-haiku-5-5' } });
    const messageInput = screen.getByPlaceholderText('Type your message...');
    await waitFor(() => expect(messageInput).toBeEnabled());
    fireEvent.change(messageInput, { target: { value: 'Hello there' } });
    fireEvent.keyDown(messageInput, { key: 'Enter' });

    await screen.findByText('Hi back');
    expect(chatService.sendMessageToSession).toHaveBeenCalledWith(
      'session-1', 'Hello there', USER_KEY, 'claude-haiku-5-5'
    );
    expect(localStorage.getItem('devdash.chatModel')).toBe('claude-haiku-5-5');
  });

  it('shows only the end of a saved key', async () => {
    render(<AIChat />);
    await waitForChatToLoad();

    expect(screen.getByText(/••••1234/)).toBeInTheDocument();
    expect(screen.queryByText(USER_KEY)).not.toBeInTheDocument();
  });

  it('blocks chatting until a key is added, then keeps it for this tab only', async () => {
    localStorage.removeItem(API_KEY_STORAGE_KEY);
    render(<AIChat />);
    await waitForChatToLoad();

    expect(screen.getByPlaceholderText('Add your Anthropic API key above to start chatting')).toBeDisabled();

    fireEvent.change(screen.getByLabelText('Anthropic API key'), { target: { value: '  sk-ant-new-key-9999  ' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save key' }));

    await waitFor(() => expect(screen.getByPlaceholderText('Type your message...')).toBeEnabled());
    expect(sessionStorage.getItem(API_KEY_STORAGE_KEY)).toBe(storedKey('sk-ant-new-key-9999'));
    expect(localStorage.getItem(API_KEY_STORAGE_KEY)).toBeNull();
    expect(screen.getByText(/this tab only/)).toBeInTheDocument();
  });

  it('remembers the key on this browser when the user asks for it', async () => {
    localStorage.removeItem(API_KEY_STORAGE_KEY);
    render(<AIChat />);
    await waitForChatToLoad();

    const rememberCheckbox = screen.getByLabelText('Remember my key on this browser');
    expect(rememberCheckbox).not.toBeChecked();
    fireEvent.click(rememberCheckbox);
    fireEvent.change(screen.getByLabelText('Anthropic API key'), { target: { value: 'sk-ant-new-key-9999' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save key' }));

    expect(localStorage.getItem(API_KEY_STORAGE_KEY)).toBe(storedKey('sk-ant-new-key-9999'));
    expect(sessionStorage.getItem(API_KEY_STORAGE_KEY)).toBeNull();
    expect(screen.getByText(/remembered/)).toBeInTheDocument();
  });

  it('restores a key kept for this tab after a refresh', async () => {
    localStorage.removeItem(API_KEY_STORAGE_KEY);
    sessionStorage.setItem(API_KEY_STORAGE_KEY, storedKey('sk-ant-tab-key-5678'));
    render(<AIChat />);
    await waitForChatToLoad();

    expect(screen.getByText(/••••5678 \(this tab only\)/)).toBeInTheDocument();
  });

  it.each([
    ['another user\'s key', storedKey(USER_KEY, 'someone-else')],
    ['an unreadable value', 'not json'],
  ])('ignores %s', async (_description, storedValue) => {
    localStorage.setItem(API_KEY_STORAGE_KEY, storedValue);
    render(<AIChat />);
    await waitForChatToLoad();

    expect(screen.getByLabelText('Anthropic API key')).toBeInTheDocument();
  });

  it('removes the key from this browser', async () => {
    sessionStorage.setItem(API_KEY_STORAGE_KEY, storedKey(USER_KEY));
    render(<AIChat />);
    await waitForChatToLoad();

    fireEvent.click(screen.getByRole('button', { name: 'Remove key' }));

    expect(localStorage.getItem(API_KEY_STORAGE_KEY)).toBeNull();
    expect(sessionStorage.getItem(API_KEY_STORAGE_KEY)).toBeNull();
    expect(screen.getByLabelText('Anthropic API key')).toBeInTheDocument();
  });

  it('explains what happens to the key in an info bubble', async () => {
    render(<AIChat />);
    await waitForChatToLoad();

    const infoButton = screen.getByRole('button', { name: 'What happens to my API key?' });
    expect(infoButton).toHaveAttribute('aria-expanded', 'false');
    fireEvent.click(infoButton);

    expect(infoButton).toHaveAttribute('aria-expanded', 'true');
    expect(screen.getByRole('note')).toHaveTextContent("It isn't saved on DevDash's servers");
  });
});
