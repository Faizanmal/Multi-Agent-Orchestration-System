"use client";

import React, { useState, useSyncExternalStore } from 'react';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { ScrollArea } from '@/components/ui/scroll-area';
import { Badge } from '@/components/ui/badge';
import { useWebSocketContext } from '@/contexts/WebSocketContext';
import { Download, Trash2, MessageSquare } from 'lucide-react';

interface ChatMessage {
  id: string;
  content: string;
  sender: string;
  timestamp: string;
  type: 'user' | 'agent' | 'system';
  agentName?: string;
}

interface ChatStorageProps {
  className?: string;
}

interface SavedChat {
  name: string;
  messages: ChatMessage[];
}

const SAVED_CHATS_KEY = 'groq_inference_chats';
const EMPTY_SAVED_CHATS: SavedChat[] = [];
let cachedSavedChatsJson: string | null | undefined;
let cachedSavedChats = EMPTY_SAVED_CHATS;
const savedChatsListeners = new Set<() => void>();

function parseSavedChats(serialized: string | null): SavedChat[] {
  if (!serialized) return EMPTY_SAVED_CHATS;
  try {
    const parsed: unknown = JSON.parse(serialized);
    if (!Array.isArray(parsed)) return EMPTY_SAVED_CHATS;
    return parsed.map((item, index): SavedChat =>
      Array.isArray(item)
        ? { name: `Saved chat ${index + 1}`, messages: item as ChatMessage[] }
        : {
            name: typeof item?.name === 'string' ? item.name : `Saved chat ${index + 1}`,
            messages: Array.isArray(item?.messages) ? item.messages : [],
          }
    );
  } catch (error) {
    console.error('Error loading stored chats:', error);
    return EMPTY_SAVED_CHATS;
  }
}

function getSavedChatsSnapshot(): SavedChat[] {
  if (typeof window === 'undefined') return EMPTY_SAVED_CHATS;
  try {
    const serialized = window.localStorage.getItem(SAVED_CHATS_KEY);
    if (serialized !== cachedSavedChatsJson) {
      cachedSavedChatsJson = serialized;
      cachedSavedChats = parseSavedChats(serialized);
    }
  } catch {
    return EMPTY_SAVED_CHATS;
  }
  return cachedSavedChats;
}

function subscribeToSavedChats(listener: () => void) {
  savedChatsListeners.add(listener);
  const handleStorage = (event: StorageEvent) => {
    if (event.key === SAVED_CHATS_KEY || event.key === null) {
      cachedSavedChatsJson = undefined;
      listener();
    }
  };
  window.addEventListener('storage', handleStorage);
  return () => {
    savedChatsListeners.delete(listener);
    window.removeEventListener('storage', handleStorage);
  };
}

function saveStoredChats(chats: SavedChat[]) {
  const serialized = JSON.stringify(chats);
  window.localStorage.setItem(SAVED_CHATS_KEY, serialized);
  cachedSavedChatsJson = serialized;
  cachedSavedChats = chats;
  savedChatsListeners.forEach((listener) => listener());
}

function clearStoredChats() {
  window.localStorage.removeItem(SAVED_CHATS_KEY);
  cachedSavedChatsJson = null;
  cachedSavedChats = EMPTY_SAVED_CHATS;
  savedChatsListeners.forEach((listener) => listener());
}

export function ChatStorage({ className }: ChatStorageProps) {
  const { messages } = useWebSocketContext();
  const storedChats = useSyncExternalStore(subscribeToSavedChats, getSavedChatsSnapshot, () => EMPTY_SAVED_CHATS);
  const [currentChatName, setCurrentChatName] = useState('');

  // Save current chat
  const saveCurrentChat = () => {
    if (messages.length === 0) {
      return;
    }

    const newChat: SavedChat = { name: currentChatName.trim() || `Chat ${new Date().toLocaleDateString()}`, messages: [...messages] };
    const updatedChats = [...storedChats, newChat];
    
    saveStoredChats(updatedChats);
    setCurrentChatName('');
    
    console.log('Chat saved successfully');
  };

  // Export chat as JSON
  const exportChat = (chatIndex?: number) => {
    const chatToExport = chatIndex !== undefined ? storedChats[chatIndex]?.messages || [] : messages;
    const dataStr = JSON.stringify(chatToExport, null, 2);
    const dataUri = 'data:application/json;charset=utf-8,'+ encodeURIComponent(dataStr);
    const exportFileDefaultName = `chat-${new Date().toISOString().split('T')[0]}.json`;
    
    const linkElement = document.createElement('a');
    linkElement.setAttribute('href', dataUri);
    linkElement.setAttribute('download', exportFileDefaultName);
    linkElement.click();
  };

  // Export chat as text
  const exportChatAsText = (chatIndex?: number) => {
    const chatToExport = chatIndex !== undefined ? storedChats[chatIndex]?.messages || [] : messages;
    const textData = chatToExport.map(msg => 
      `[${new Date(msg.timestamp).toLocaleString()}] ${msg.sender}: ${msg.content}`
    ).join('\n\n');
    
    const dataUri = 'data:text/plain;charset=utf-8,'+ encodeURIComponent(textData);
    const exportFileDefaultName = `chat-${new Date().toISOString().split('T')[0]}.txt`;
    
    const linkElement = document.createElement('a');
    linkElement.setAttribute('href', dataUri);
    linkElement.setAttribute('download', exportFileDefaultName);
    linkElement.click();
  };

  // Delete stored chat
  const deleteChat = (chatIndex: number) => {
    const updatedChats = storedChats.filter((_, index) => index !== chatIndex);
    saveStoredChats(updatedChats);
  };

  // Clear all chats
  const clearAllChats = () => {
    if (confirm('Are you sure you want to delete all stored chats?')) {
      clearStoredChats();
    }
  };

  const formatChatPreview = (chat: ChatMessage[]) => {
    const firstUserMessage = chat.find(msg => msg.type === 'user');
    return firstUserMessage ? firstUserMessage.content.substring(0, 50) + '...' : 'Empty chat';
  };

  const getChatTimestamp = (chat: ChatMessage[]) => {
    if (chat.length === 0) return '';
    return new Date(chat[0].timestamp).toLocaleDateString();
  };

  return (
    <Card className={className}>
      <CardHeader>
        <div className="flex items-center justify-between">
          <CardTitle className="text-lg font-semibold">Chat Storage</CardTitle>
          <Badge variant="outline">
            {storedChats.length} saved chats
          </Badge>
        </div>
      </CardHeader>
      <CardContent>
        <div className="space-y-4">
          {/* Save current chat */}
          <div className="space-y-2">
            <div className="flex items-center space-x-2">
              <input
                type="text"
                placeholder="Chat name (optional)"
                value={currentChatName}
                onChange={(e) => setCurrentChatName(e.target.value)}
                className="flex-1 px-3 py-2 border rounded-md text-sm"
              />
              <Button
                onClick={saveCurrentChat}
                disabled={messages.length === 0}
                size="sm"
              >
                Save
              </Button>
            </div>
            <div className="flex space-x-2">
              <Button
                onClick={() => exportChat()}
                disabled={messages.length === 0}
                variant="outline"
                size="sm"
              >
                <Download className="h-3 w-3 mr-1" />
                Export JSON
              </Button>
              <Button
                onClick={() => exportChatAsText()}
                disabled={messages.length === 0}
                variant="outline"
                size="sm"
              >
                <Download className="h-3 w-3 mr-1" />
                Export TXT
              </Button>
            </div>
          </div>

          {/* Stored chats */}
          <div className="border-t pt-4">
            <div className="flex items-center justify-between mb-3">
              <h4 className="text-sm font-medium">Saved Chats</h4>
              {storedChats.length > 0 && (
                <Button
                  onClick={clearAllChats}
                  variant="destructive"
                  size="sm"
                >
                  <Trash2 className="h-3 w-3" />
                </Button>
              )}
            </div>
            
            <ScrollArea className="h-48">
              {storedChats.length === 0 ? (
                <div className="text-center text-muted-foreground py-8">
                  <MessageSquare className="h-8 w-8 mx-auto mb-2 opacity-50" />
                  <p className="text-sm">No saved chats</p>
                </div>
              ) : (
                <div className="space-y-2">
                  {storedChats.map((chat, index) => (
                    <div
                      key={index}
                      className="border rounded-lg p-3 bg-muted/30"
                    >
                      <div className="flex items-center justify-between mb-2">
                        <div className="text-xs text-muted-foreground">
                          {getChatTimestamp(chat.messages)}
                        </div>
                        <div className="flex space-x-1">
                          <Button
                            onClick={() => exportChat(index)}
                            variant="ghost"
                            size="sm"
                          >
                            <Download className="h-3 w-3" />
                          </Button>
                          <Button
                            onClick={() => deleteChat(index)}
                            variant="ghost"
                            size="sm"
                          >
                            <Trash2 className="h-3 w-3" />
                          </Button>
                        </div>
                      </div>
                      <div className="text-sm">
                        <strong className="block truncate">{chat.name}</strong>
                        <span className="block truncate text-muted-foreground">{formatChatPreview(chat.messages)}</span>
                      </div>
                      <div className="text-xs text-muted-foreground mt-1">
                        {chat.messages.length} messages
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </ScrollArea>
          </div>
        </div>
      </CardContent>
    </Card>
  );
}
