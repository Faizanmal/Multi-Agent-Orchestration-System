"use client";

import { useCallback, useEffect, useRef, useState } from 'react';
import { toast } from './use-toast';

interface WebSocketMessage {
  type: string;
  [key: string]: unknown;
}

interface UseWebSocketOptions {
  url: string;
  onMessage?: (message: WebSocketMessage) => void;
  onConnect?: () => void;
  onDisconnect?: () => void;
  onError?: (error: Event) => void;
}

interface UseWebSocketReturn {
  sendMessage: (message: Record<string, unknown>) => void;
  connectionStatus: 'connecting' | 'connected' | 'disconnected' | 'error';
  lastMessage: WebSocketMessage | null;
  connect: () => void;
  disconnect: () => void;
}

const MAX_RECONNECT_ATTEMPTS = 5;
const HEARTBEAT_INTERVAL_MS = 25_000;
const HEARTBEAT_TIMEOUT_MS = 8_000;

/** Each hook owns its socket so separate chats cannot replace or receive each other's connection. */
export function useWebSocket({
  url,
  onMessage,
  onConnect,
  onDisconnect,
  onError,
}: UseWebSocketOptions): UseWebSocketReturn {
  const [connectionStatus, setConnectionStatus] = useState<UseWebSocketReturn['connectionStatus']>('disconnected');
  const [lastMessage, setLastMessage] = useState<WebSocketMessage | null>(null);
  const socketRef = useRef<WebSocket | null>(null);
  const reconnectTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const heartbeatIntervalRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const heartbeatTimeoutRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const reconnectAttemptsRef = useRef(0);
  const callbacksRef = useRef({ onMessage, onConnect, onDisconnect, onError });
  const connectRef = useRef<() => void>(() => {});
  const mountedRef = useRef(false);
  const manuallyClosedRef = useRef(false);

  useEffect(() => {
    callbacksRef.current = { onMessage, onConnect, onDisconnect, onError };
  }, [onMessage, onConnect, onDisconnect, onError]);

  const clearTimers = useCallback(() => {
    if (reconnectTimerRef.current) clearTimeout(reconnectTimerRef.current);
    if (heartbeatIntervalRef.current) clearInterval(heartbeatIntervalRef.current);
    if (heartbeatTimeoutRef.current) clearTimeout(heartbeatTimeoutRef.current);
    reconnectTimerRef.current = null;
    heartbeatIntervalRef.current = null;
    heartbeatTimeoutRef.current = null;
  }, []);

  const disconnect = useCallback(() => {
    manuallyClosedRef.current = true;
    reconnectAttemptsRef.current = 0;
    clearTimers();
    const socket = socketRef.current;
    socketRef.current = null;
    if (socket && socket.readyState < WebSocket.CLOSING) socket.close(1000, 'Disconnected by user');
    if (mountedRef.current) setConnectionStatus('disconnected');
  }, [clearTimers]);

  const connect = useCallback(() => {
    const target = url.trim();
    if (!target || !mountedRef.current) {
      setConnectionStatus('disconnected');
      return;
    }
    manuallyClosedRef.current = false;
    const existing = socketRef.current;
    if (existing && (existing.readyState === WebSocket.CONNECTING || existing.readyState === WebSocket.OPEN)) return;
    if (typeof window === 'undefined' || typeof WebSocket === 'undefined') return;

    clearTimers();
    setConnectionStatus('connecting');
    try {
      const socketUrl = new URL(target);
      let token: string | null = null;
      try {
        token = window.localStorage.getItem('access_token') || window.localStorage.getItem('token');
      } catch {
        // Cookie-authenticated websocket deployments can still connect when storage is unavailable.
      }
      if (token) socketUrl.searchParams.set('token', token);

      const socket = new WebSocket(socketUrl.toString());
      socketRef.current = socket;

      socket.onopen = () => {
        if (socketRef.current !== socket) return;
        reconnectAttemptsRef.current = 0;
        setConnectionStatus('connected');
        callbacksRef.current.onConnect?.();
        heartbeatIntervalRef.current = setInterval(() => {
          if (socket.readyState !== WebSocket.OPEN) return;
          try {
            socket.send(JSON.stringify({ type: 'ping' }));
            if (heartbeatTimeoutRef.current) clearTimeout(heartbeatTimeoutRef.current);
            heartbeatTimeoutRef.current = setTimeout(() => socket.close(4000, 'Heartbeat timeout'), HEARTBEAT_TIMEOUT_MS);
          } catch {
            socket.close(4000, 'Heartbeat failed');
          }
        }, HEARTBEAT_INTERVAL_MS);
      };

      socket.onmessage = (event) => {
        if (socketRef.current !== socket) return;
        try {
          const message = JSON.parse(String(event.data)) as WebSocketMessage;
          if (message.type === 'pong') {
            if (heartbeatTimeoutRef.current) clearTimeout(heartbeatTimeoutRef.current);
            heartbeatTimeoutRef.current = null;
            return;
          }
          setLastMessage(message);
          callbacksRef.current.onMessage?.(message);
        } catch {
          // Ignore malformed frames; the socket remains usable for subsequent messages.
        }
      };

      socket.onerror = (event) => {
        if (socketRef.current !== socket) return;
        setConnectionStatus('error');
        callbacksRef.current.onError?.(event);
      };

      socket.onclose = () => {
        if (socketRef.current !== socket) return;
        socketRef.current = null;
        clearTimers();
        callbacksRef.current.onDisconnect?.();
        if (!mountedRef.current || manuallyClosedRef.current) {
          setConnectionStatus('disconnected');
          return;
        }
        if (reconnectAttemptsRef.current >= MAX_RECONNECT_ATTEMPTS) {
          setConnectionStatus('error');
          return;
        }
        reconnectAttemptsRef.current += 1;
        setConnectionStatus('disconnected');
        const delay = Math.min(1_000 * 1.5 ** reconnectAttemptsRef.current, 20_000);
        reconnectTimerRef.current = setTimeout(() => connectRef.current(), delay);
      };
    } catch (error) {
      setConnectionStatus('error');
      callbacksRef.current.onError?.(new Event('error'));
      console.warn('Unable to initialize chat WebSocket:', error);
    }
  }, [clearTimers, url]);

  useEffect(() => {
    connectRef.current = connect;
  }, [connect]);

  useEffect(() => {
    mountedRef.current = true;
    manuallyClosedRef.current = false;
    const startupTimer = window.setTimeout(() => {
      if (mountedRef.current) connectRef.current();
    }, 0);
    return () => {
      window.clearTimeout(startupTimer);
      mountedRef.current = false;
      manuallyClosedRef.current = true;
      clearTimers();
      const socket = socketRef.current;
      socketRef.current = null;
      if (socket && socket.readyState < WebSocket.CLOSING) socket.close(1000, 'Chat view changed');
    };
  }, [clearTimers, connect]);

  const sendMessage = useCallback((message: Record<string, unknown>) => {
    const socket = socketRef.current;
    if (socket?.readyState === WebSocket.OPEN) {
      socket.send(JSON.stringify(message));
      return;
    }
    toast({
      title: 'Connection Error',
      description: 'Unable to send the message yet. Reconnecting now; please try again shortly.',
      variant: 'destructive',
    });
    if (connectionStatus !== 'connecting') connect();
  }, [connect, connectionStatus]);

  return { sendMessage, connectionStatus, lastMessage, connect, disconnect };
}
