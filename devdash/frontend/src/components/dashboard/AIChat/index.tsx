// components/dashboard/AIChat/index.tsx
import React, { useState, useEffect, useRef, useCallback } from 'react';
import { ChatMessage, ChatModel, ChatSessionPreview } from '../../../types';
import { MessageList } from './MessageList';
import { ChatInput } from './ChatInput';
import { ChatSettings } from './ChatSettings';
import { SessionList } from './SessionList';
import { updateSessionsAfterMessage } from './sessionPreviews';
import { chatService } from '../../../services/aiChatService';
import { forgetApiKey, loadApiKey, loadModel, SavedApiKey, saveApiKey, saveModel } from '../../../services/chatSettings';
import { useAuth } from '@/contexts/auth-context';
import { useToast } from '@/hooks/use-toast';
import { Button } from '@/components/ui/button';
import { PanelLeftClose, PanelLeftOpen } from 'lucide-react';

export const AIChat: React.FC = () => {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [sessions, setSessions] = useState<ChatSessionPreview[]>([]);
  const [activeSessionId, setActiveSessionId] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [showSessions, setShowSessions] = useState(true);
  // The dashboard only renders this panel once the user is known.
  const username = useAuth().user?.username ?? '';
  const [savedKey, setSavedKey] = useState<SavedApiKey | null>(() => loadApiKey(username));
  const apiKey = savedKey?.apiKey;
  const [models, setModels] = useState<ChatModel[]>([]);
  const [model, setModel] = useState<string>(() => loadModel() ?? '');
  const { toast } = useToast();

  const isInitialMount = useRef(true);

  useEffect(() => {
    let cancelled = false;
    chatService.listModels()
      .then((response) => {
        if (cancelled) return;
        const available = response.data.models;
        setModels(available);
        // Keep the remembered choice only if it is still offered.
        setModel((current) =>
          available.some((option) => option.id === current) ? current : response.data.default
        );
      })
      .catch((error) => {
        console.error('Error loading chat models:', error);
      });
    return () => { cancelled = true; };
  }, []);

  const handleSaveKey = (newKey: SavedApiKey) => {
    setSavedKey(newKey);
    saveApiKey(username, newKey);
  };

  const handleRemoveKey = () => {
    setSavedKey(null);
    forgetApiKey();
  };

  const handleModelChange = (newModel: string) => {
    setModel(newModel);
    saveModel(newModel);
  };


  const loadSessionMessages = useCallback(async (sessionId: string) => {
    setIsLoading(true);
    try {
      const response = await chatService.getSession(sessionId);
      setMessages(response.data.session?.messages || []);
    } catch (error) {
      console.error(`Error loading messages for session ${sessionId}:`, error);
      toast({ title: "Error", description: "Failed to load chat messages", variant: "destructive" });
    } finally {
      setIsLoading(false);
    }
  }, [toast]);

  const handleCreateSession = useCallback(async () => {
    setIsLoading(true);
    try {
      const response = await chatService.createSession();
      const sessionData = response.data;

      // Create a preview for the new session to add to the list
      const newSessionPreview: ChatSessionPreview = {
        id: sessionData.session_id,
        user_id: sessionData.user_id,
        created_at: new Date(sessionData.created_at),
        updated_at: new Date(sessionData.created_at),
        preview: "New Conversation"
      };

      setSessions(prev => [newSessionPreview, ...prev]);
      setActiveSessionId(newSessionPreview.id);
      setMessages([]);

    } catch (error) {
      console.error('Error creating new session:', error);
      toast({ title: "Error", description: "Failed to create new chat session", variant: "destructive" });
    } finally {
      setIsLoading(false);
    }
  }, [toast]);

  const loadSessions = useCallback(async () => {
    setIsLoading(true);
    try {
      const response = await chatService.listSessions();
      const sessionsList = response.data?.sessions || [];
      setSessions(sessionsList);

      if (sessionsList.length > 0) {
        // Functional form so this does not need to read activeSessionId, which
        // would otherwise churn the callback identity on every session switch.
        setActiveSessionId(prev => prev ?? sessionsList[0].id);
      } else {
        handleCreateSession();
      }
    } catch (error) {
      console.error('Error loading sessions:', error);
      toast({ title: "Error", description: "Failed to load chat sessions", variant: "destructive" });
    } finally {
      setIsLoading(false);
    }
  }, [toast, handleCreateSession]);

  useEffect(() => {
    if (isInitialMount.current) {
      isInitialMount.current = false;
      loadSessions();
    }
  }, [loadSessions]);

  // Clearing messages when there is no active session happens in
  // handleDeleteSession, the only place that unsets it — an effect would be a
  // cascading render.
  useEffect(() => {
    if (activeSessionId) {
      // Fetching the messages for the selected session is a genuine
      // external-system sync, but it raises the loading flag before the request
      // starts and the rule traces that synchronous setState through the call
      // graph. See the same note in CodingChallenges.
      // eslint-disable-next-line react-hooks/set-state-in-effect
      loadSessionMessages(activeSessionId);
    }
  }, [activeSessionId, loadSessionMessages]);

  const handleDeleteSession = async (sessionId: string) => {
    if (!window.confirm('Are you sure you want to delete this chat session?')) {
      return;
    }
    setIsLoading(true);
    try {
      await chatService.deleteSession(sessionId);
      toast({ title: "Success", description: "Chat session deleted" });
      
      // After deleting, reload the session list
      const response = await chatService.listSessions();
      const sessionsList = response.data?.sessions || [];
      setSessions(sessionsList);
      
      if (activeSessionId === sessionId) {
        if (sessionsList.length > 0) {
          setActiveSessionId(sessionsList[0].id);
        } else {
          setActiveSessionId(null);
          setMessages([]);
        }
      }
    } catch (error) {
      console.error(`Error deleting session ${sessionId}:`, error);
      toast({ title: "Error", description: "Failed to delete chat session", variant: "destructive" });
    } finally {
      setIsLoading(false);
    }
  };

  const handleSendMessage = async (content: string) => {
    if (!activeSessionId || !apiKey || !model) return;
    
    const optimisticMessage: ChatMessage = {
      id: Math.random(),
      role: 'user',
      content,
      timestamp: new Date()
    };

    setMessages(prev => [...prev, optimisticMessage]);
    setIsLoading(true);

    try {
      const response = await chatService.sendMessageToSession(activeSessionId, content, apiKey, model);
      const { user_message, ai_response } = response.data;
      
      // Replace optimistic message with server-confirmed messages
      setMessages(prev => [
        ...prev.filter(m => m.id !== optimisticMessage.id),
        user_message,
        ai_response
      ]);
      
      setSessions(prev => updateSessionsAfterMessage(prev, activeSessionId, content, new Date()));

    } catch (error) {
      console.error('Error sending message:', error);
      // The backend's messages about the key or model (rejected key, no credit,
      // rate limit) are written for the user, so show them as they are.
      const description = error instanceof Error && error.message
        ? error.message
        : "Failed to send message.";
      toast({ title: "Message not sent", description, variant: "destructive" });
      // Roll back optimistic update
      setMessages(prev => prev.filter(msg => msg.id !== optimisticMessage.id));
    } finally {
      setIsLoading(false);
    }
  };

  const toggleSessionPanel = () => setShowSessions(!showSessions);

  return (
    <div className="flex h-full overflow-hidden">
      {showSessions && (
        <div className="w-50 border-r flex flex-col flex-shrink-0">
          <SessionList
            sessions={sessions}
            activeSessionId={activeSessionId}
            onSelectSession={setActiveSessionId}
            onCreateSession={handleCreateSession}
            onDeleteSession={handleDeleteSession}
          />
        </div>
      )}
      
      <div className="flex-1 flex flex-col overflow-hidden">
        <div className="border-b p-2 flex items-center justify-between flex-shrink-0">
          <Button variant="ghost" size="sm" onClick={toggleSessionPanel} className="mr-2">
            {showSessions ? <PanelLeftClose size={16} /> : <PanelLeftOpen size={16} />}
          </Button>
          <span className="text-sm font-medium flex-1">
            {activeSessionId ? 'Chat Session' : 'No Active Session'}
          </span>
          <Button variant="ghost" size="sm" onClick={handleCreateSession} className="text-blue-500">
            New Chat
          </Button>
        </div>
        
        <ChatSettings
          savedKey={savedKey}
          onSaveKey={handleSaveKey}
          onRemoveKey={handleRemoveKey}
          models={models}
          model={model}
          onModelChange={handleModelChange}
        />

        <MessageList messages={messages} isLoading={isLoading} />

        <div className="flex-shrink-0">
            <ChatInput
              onSend={handleSendMessage}
              disabled={isLoading || !activeSessionId || !apiKey || !model}
              placeholder={apiKey ? 'Type your message...' : 'Add your Anthropic API key above to start chatting'}
            />
        </div>
      </div>
    </div>
  );
};
