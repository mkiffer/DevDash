// services/aiChatService.ts
import { APIResponse, ChatSession } from '../types';
import { apiRequest } from './apiService';

import {
  CreateSessionPayload,
  SendMessagePayload,
  ChatSessionPreview,
  ChatModelsPayload
} from '../types';

export const chatService = {
    /**
   * Creates a new chat session.
   */
  createSession(): Promise<APIResponse<CreateSessionPayload>> {
    return apiRequest('/chat/sessions', 'POST');
  },

  /**
   * Retrieves a list of all chat sessions with previews.
   */
  listSessions(): Promise<APIResponse<{ sessions: ChatSessionPreview[] }>> {
    return apiRequest('/chat/sessions', 'GET');
  },

  /**
   * Retrieves a single, full chat session including all its messages.
   */
  getSession(sessionId: string): Promise<APIResponse<{ session: ChatSession }>> {
    return apiRequest(`/chat/sessions/${sessionId}`, 'GET');
  },

  /**
   * Deletes a specific chat session.
   */
  deleteSession(sessionId: string): Promise<APIResponse<null>> {
    return apiRequest(`/chat/sessions/${sessionId}`, 'DELETE');
  },

  /**
   * Lists the models the user can choose between, and the default one.
   */
  listModels(): Promise<APIResponse<ChatModelsPayload>> {
    return apiRequest('/chat/models', 'GET');
  },

  /**
   * Sends a message to a specific session and gets the AI's response.
   * The API key is the user's own; the backend uses it for this call only.
   */
  sendMessageToSession(
    sessionId: string,
    message: string,
    apiKey: string,
    model: string
  ): Promise<APIResponse<SendMessagePayload>> {
    return apiRequest(`/chat/sessions/${sessionId}/messages`, 'POST', {
      message,
      api_key: apiKey,
      model,
    });
  },
}