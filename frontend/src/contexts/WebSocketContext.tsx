"use client";

import React, { createContext, useContext, useEffect, useState, useCallback } from 'react';
import { useWebSocket } from '@/hooks/useWebSocket';
import { getWebSocketBaseUrl } from '@/lib/websocket-url';
import { useAgent } from './AgentContext';
import apiClient, { getSessions, createSession } from '@/lib/api';
import type { Session } from '@/lib/api';

interface WebSocketMessage {
  type: string;
  [key: string]: unknown;
}

interface ChatMessageWebSocket {
  type: 'chat_message';
  message: {
    id: string;
    content: string;
    sender: string;
    timestamp: string;
    message_type: string;
  };
}

interface AgentResponseWebSocket {
  type: 'agent_response';
  response: {
    content: string;
    orchestrator?: string;
    agent_id?: string;
    error?: boolean;
    [key: string]: unknown;
  };
  original_message_id?: string;
  timestamp?: string;
}

interface ConnectionEstablishedWebSocket {
  type: 'connection_established';
  session_id: string;
  message: string;
}

interface StreamStartWebSocket {
  type: 'stream_start';
  message: string;
}

interface StreamChunkWebSocket {
  type: 'stream_chunk';
  chunk: string;
}

interface StreamEndWebSocket {
  type: 'stream_end';
}

interface ErrorWebSocket {
  type: 'error';
  message: string;
}

interface TaskCompletedWebSocket {
  type: 'task_completed';
  result?: string;
  [key: string]: unknown;
}

interface PingWebSocket {
  type: 'ping';
}

interface PongWebSocket {
  type: 'pong';
}

type WebSocketMessageType = 
  | ChatMessageWebSocket
  | AgentResponseWebSocket
  | ConnectionEstablishedWebSocket
  | StreamStartWebSocket
  | StreamChunkWebSocket
  | StreamEndWebSocket
  | ErrorWebSocket
  | TaskCompletedWebSocket
  | PingWebSocket
  | PongWebSocket
  | WebSocketMessage;

interface ChatMessage {
  id: string;
  content: string;
  sender: string;
  timestamp: string;
  type: 'user' | 'agent' | 'system';
  agentName?: string;
}

interface WebSocketContextType {
  isConnected: boolean;
  sendChatMessage: (content: string) => Promise<void>;
  messages: ChatMessage[];
  connectionStatus: 'connecting' | 'connected' | 'disconnected' | 'error';
  sessionId: string;
  setSessionId: (sessionId: string) => void;
  clearMessages: () => void;
  sendPing: () => void;
}

const WebSocketContext = createContext<WebSocketContextType | undefined>(undefined);

export const useWebSocketContext = () => {
  const context = useContext(WebSocketContext);
  if (!context) {
    throw new Error('useWebSocketContext must be used within a WebSocketProvider');
  }
  return context;
};

interface WebSocketProviderProps {
  children: React.ReactNode;
}

export function WebSocketProvider({ children }: WebSocketProviderProps) {
  // Always validate the saved session against the signed-in user's sessions.
  const [sessionId, setSessionId] = useState('initializing...');
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  
  // Initialize session with backend API
  useEffect(() => {
    const initializeSession = async () => {
      try {
        
        // First, try to get existing sessions
        const sessionsResponse = await getSessions();
        
        const sessions = sessionsResponse.results;
        let savedSessionId = '';
        try {
          savedSessionId = localStorage.getItem('currentSessionId') || '';
        } catch {
          // Browser storage may be unavailable; choose from server sessions.
        }

        // Reuse a saved session only when it belongs to this account and is active.
        let targetSession = sessions.find((s: Session) =>
          s.id === savedSessionId && s.is_active
        );

        if (!targetSession) targetSession = sessions.find((s: Session) =>
          s.is_active && (s.name === 'default-session' || s.name.includes('default'))
        );

        if (!targetSession) targetSession = sessions.find((s: Session) => s.is_active);

        if (!targetSession) {
          targetSession = await createSession({ name: `default-session-${Date.now()}` });
        }

        setMessages(() => {
          try {
            const saved = localStorage.getItem(`chatMessages:${targetSession!.id}`);
            if (!saved) return [];
            const parsed = JSON.parse(saved);
            return Array.isArray(parsed) ? parsed : [];
          } catch {
            return [];
          }
        });
        setSessionId(targetSession.id);
        try {
          localStorage.setItem('currentSessionId', targetSession.id);
        } catch {
          // The server session remains usable when browser storage is disabled.
        }
      } catch (error) {
        console.error('Failed to initialize chat session:', error);
        setMessages(prev => [...prev, {
          id: `system-${Date.now()}`,
          content: 'Could not load your chat session. Check your connection and refresh to try again.',
          sender: 'system', timestamp: new Date().toISOString(), type: 'system',
        }]);
      }
    };

    initializeSession();
  }, []);

  const { addMessage } = useAgent();

  // Save messages to localStorage whenever they change
  useEffect(() => {
    if (typeof window !== 'undefined') {
      try {
        if (sessionId !== 'initializing...') {
          localStorage.setItem(`chatMessages:${sessionId}`, JSON.stringify(messages));
          localStorage.setItem('currentSessionId', sessionId);
        }
      } catch {
        // Chat remains usable when browser storage is disabled or full.
      }
    }
  }, [messages, sessionId]);

  // WebSocket URL construction - using the correct path for session-based WebSocket
  // Only create WebSocket URL if session is properly initialized
  const wsUrl = sessionId !== 'initializing...' ? 
    `${getWebSocketBaseUrl()}/ws/session/${sessionId}/` :
    '';
    
  // Debug WebSocket URL construction
  useEffect(() => {
    if (wsUrl && sessionId !== 'initializing...') {
    }
  }, [wsUrl, sessionId]);

  const clearMessages = useCallback(() => {
    setMessages([]);
  }, []);

  const handleMessage = useCallback((message: WebSocketMessageType) => {

    switch (message.type) {
      case 'connection_established':
        break;

      case 'chat_message':
        const chatMessage = message as ChatMessageWebSocket;
        const chatMsg: ChatMessage = {
          id: chatMessage.message.id,
          content: chatMessage.message.content,
          sender: chatMessage.message.sender,
          timestamp: chatMessage.message.timestamp,
          // SessionConsumer emits chat_message for user-authored messages; agent replies use agent_response.
          type: 'user'
        };
        setMessages(prev => [...prev, chatMsg]);
        
        // Also add to agent context
        addMessage({
          content: chatMsg.content,
          sender: chatMsg.sender,
          type: 'text'
        });
        break;

      case 'agent_response':
        const agentMessage = message as AgentResponseWebSocket;
        const agentMsg: ChatMessage = {
          id: `agent-${Date.now()}-${Math.random().toString(36).substr(2, 9)}`,
          content: agentMessage.response.content || JSON.stringify(agentMessage.response),
          sender: 'agent',
          timestamp: agentMessage.timestamp || new Date().toISOString(),
          type: 'agent',
          agentName: agentMessage.response.orchestrator || 'AI Assistant'
        };
        setMessages(prev => [...prev, agentMsg]);
        
        // Also add to agent context
        addMessage({
          content: agentMsg.content,
          sender: agentMsg.agentName || 'AI Assistant',
          type: 'text'
        });
        break;

      case 'stream_start':
        // Add system message for stream start
        const streamStartMsg: ChatMessage = {
          id: `stream-start-${Date.now()}`,
          content: 'Agent is processing your request...',
          sender: 'system',
          timestamp: new Date().toISOString(),
          type: 'system'
        };
        setMessages(prev => [...prev, streamStartMsg]);
        break;

      case 'stream_chunk':
        // Handle streaming response
        break;

      case 'stream_end':
        // Add system message for stream end
        const streamEndMsg: ChatMessage = {
          id: `stream-end-${Date.now()}`,
          content: 'Processing complete',
          sender: 'system',
          timestamp: new Date().toISOString(),
          type: 'system'
        };
        setMessages(prev => [...prev, streamEndMsg]);
        break;

      case 'error':
        const errorMessage = message as ErrorWebSocket;
        console.error('WebSocket error:', errorMessage.message);
        const errorMsg: ChatMessage = {
          id: `error-${Date.now()}`,
          content: `Error: ${errorMessage.message}`,
          sender: 'system',
          timestamp: new Date().toISOString(),
          type: 'system'
        };
        setMessages(prev => [...prev, errorMsg]);
        break;

      case 'task_completed':
        const taskMessage = message as TaskCompletedWebSocket;
        const taskMsg: ChatMessage = {
          id: `task-${Date.now()}`,
          content: `Task completed: ${taskMessage.result || 'Task finished successfully'}`,
          sender: 'system',
          timestamp: new Date().toISOString(),
          type: 'system'
        };
        setMessages(prev => [...prev, taskMsg]);
        break;

      case 'session_deleted':
        const sessionDeletedMessage = message as WebSocketMessage & { session_id: string };
        const deletedSessionId = sessionDeletedMessage.session_id;
        if (sessionId === deletedSessionId) {
          // If the deleted session is the current one, switch to a new one
          // This logic can be improved to select a specific session
          setSessionId('initializing...');
        }
        break;

      case 'ping':
        // Ping messages are handled by the WebSocket hook
        break;

      case 'pong':
        // Pong messages are handled by the WebSocket hook
        break;

      default:
        // Handle unknown message types as system messages
        const unknownMsg: ChatMessage = {
          id: `unknown-${Date.now()}`,
          content: `Received unknown message type: ${message.type}`,
          sender: 'system',
          timestamp: new Date().toISOString(),
          type: 'system'
        };
        setMessages(prev => [...prev, unknownMsg]);
    }
  }, [addMessage, sessionId]);

  const { sendMessage, connectionStatus } = useWebSocket({
    url: wsUrl, // Will be empty string during initialization
    onMessage: handleMessage,
    onConnect: () => {
    },
    onDisconnect: () => {
    },
    onError: () => {
      // Error handling without using the error parameter
    },
  });

  const sendChatMessage = useCallback(async (content: string) => {
    const messageContent = content.trim();
    if (!messageContent) return;

    if (connectionStatus === 'connected') {
      sendMessage({ type: 'chat_message', content: messageContent, message_type: 'text', metadata: {} });
      return;
    }

    if (!sessionId || sessionId === 'initializing...') {
      setMessages(prev => [...prev, {
        id: `system-${Date.now()}`,
        content: 'Your chat is still initializing. Please try sending again in a moment.',
        sender: 'system', timestamp: new Date().toISOString(), type: 'system',
      }]);
      return;
    }

    const optimisticId = `pending-${Date.now()}`;
    const userMessage: ChatMessage = {
      id: optimisticId, content: messageContent, sender: 'You',
      timestamp: new Date().toISOString(), type: 'user',
    };
    setMessages(prev => [...prev, userMessage]);
    addMessage({ content: messageContent, sender: 'You', type: 'text' });

    try {
      const response = await apiClient.sendMessage(sessionId, { content: messageContent, message_type: 'text' });
      const responseTo = typeof response.metadata?.response_to === 'string' ? response.metadata.response_to : undefined;
      const agentMessage: ChatMessage = {
        id: response.id || `agent-${Date.now()}`,
        content: response.content,
        sender: 'agent',
        timestamp: response.created_at,
        type: 'agent',
        agentName: 'AI Assistant',
      };
      setMessages(prev => prev.map(message => message.id === optimisticId
        ? { ...message, id: responseTo || optimisticId }
        : message
      ).concat(agentMessage));
      addMessage({ content: agentMessage.content, sender: 'AI Assistant', type: 'text' });
    } catch (error) {
      const detail = error instanceof Error ? error.message : 'The message could not be sent.';
      setMessages(prev => [...prev, {
        id: `system-${Date.now()}`,
        content: `Message not sent: ${detail}`,
        sender: 'system', timestamp: new Date().toISOString(), type: 'system',
      }]);
    }
  }, [sendMessage, connectionStatus, sessionId, addMessage]);

  const sendPing = useCallback(() => {
    const pingMessage = {
      type: 'ping'
    };
    sendMessage(pingMessage);
  }, [sendMessage]);

  // Add a system message when connection is established
  useEffect(() => {
    if (connectionStatus === 'connected') {
      const systemMsg: ChatMessage = {
        id: `system-${Date.now()}`,
        content: 'Connected to multi-agent system',
        sender: 'system',
        timestamp: new Date().toISOString(),
        type: 'system'
      };
      setTimeout(() => { setMessages(prev => [...prev, systemMsg]); }, 0)
    }
  }, [connectionStatus]);

  const contextValue: WebSocketContextType = {
    isConnected: connectionStatus === 'connected',
    sendChatMessage,
    messages,
    connectionStatus,
    sessionId,
    setSessionId,
    clearMessages,
    sendPing
  };

  return (
    <WebSocketContext.Provider value={contextValue}>
      {children}
    </WebSocketContext.Provider>
  );
}
