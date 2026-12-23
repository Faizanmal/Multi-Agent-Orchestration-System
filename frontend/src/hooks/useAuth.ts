'use client';

/**
 * Legacy hook — prefer `@/contexts/AuthContext`.
 * Kept for AuthForm and other older callers; access tokens stay in memory and
 * refresh tokens are held in an HttpOnly cookie by the API.
 */
import { useState, useCallback } from 'react';
import { getAccessToken, setAccessToken } from '@/lib/access-token';

const cookieAuthHeaders = { 'Content-Type': 'application/json', 'X-Auth-Transport': 'cookie' };

interface LoginCredentials {
  username: string;
  password: string;
}

interface RegisterData extends LoginCredentials {
  email: string;
}

export function useAuth() {
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const apiUrl = process.env.NEXT_PUBLIC_API_URL || 'http://127.0.0.1:8000';

  const login = useCallback(async (credentials: LoginCredentials): Promise<boolean> => {
    setLoading(true);
    setError(null);

    try {
      const identifier = credentials.username.trim();
      const body = identifier.includes('@')
        ? { email: identifier.toLowerCase(), password: credentials.password }
        : { email: identifier, password: credentials.password };

      // Prefer email; if username was given without @, try as email first then legacy login
      let response = await fetch(`${apiUrl}/api/auth/v2/login/`, {
        method: 'POST',
        headers: cookieAuthHeaders,
        credentials: 'include',
        body: JSON.stringify(body),
      });

      if (!response.ok && !identifier.includes('@')) {
        response = await fetch(`${apiUrl}/api/auth/login/`, {
          method: 'POST',
          headers: cookieAuthHeaders,
          credentials: 'include',
          body: JSON.stringify({ username: identifier, password: credentials.password }),
        });
      }

      if (!response.ok) {
        const data = await response.json().catch(() => ({}));
        throw new Error(data.error || data.detail || 'Login failed');
      }

      const data = await response.json();
      const access = data.access_token || data.access;
      if (access) setAccessToken(access);
      if (data.user) localStorage.setItem('user', JSON.stringify(data.user));
      return true;
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Login failed');
      return false;
    } finally {
      setLoading(false);
    }
  }, [apiUrl]);

  const register = useCallback(async (userData: RegisterData): Promise<boolean> => {
    setLoading(true);
    setError(null);

    try {
      const response = await fetch(`${apiUrl}/api/auth/v2/register/`, {
        method: 'POST',
        headers: cookieAuthHeaders,
        credentials: 'include',
        body: JSON.stringify({
          email: userData.email,
          password: userData.password,
          username: userData.username,
        }),
      });

      if (!response.ok) {
        const data = await response.json().catch(() => ({}));
        throw new Error(data.error || data.detail || 'Registration failed');
      }

      const responseData = await response.json();
      if (responseData.access_token) setAccessToken(responseData.access_token);
      if (responseData.user) localStorage.setItem('user', JSON.stringify(responseData.user));
      return true;
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Registration failed');
      return false;
    } finally {
      setLoading(false);
    }
  }, [apiUrl]);

  const logout = useCallback(() => {
    const access = getAccessToken();
    if (access) {
      void fetch(`${apiUrl}/api/auth/logout-current/`, {
        method: 'POST',
        headers: { ...cookieAuthHeaders, Authorization: `Bearer ${access}` },
        credentials: 'include',
        body: JSON.stringify({}),
      }).catch(() => {});
    }
    setAccessToken(null);
    localStorage.removeItem('auth_token');
    localStorage.removeItem('token');
    localStorage.removeItem('refreshToken');
    localStorage.removeItem('user');
  }, [apiUrl]);

  const refreshToken = useCallback(async (): Promise<boolean> => {
    try {
      const response = await fetch(`${apiUrl}/api/auth/refresh/`, {
        method: 'POST',
        headers: cookieAuthHeaders,
        credentials: 'include',
        body: JSON.stringify({}),
      });
      if (!response.ok) return false;
      const data = await response.json();
      if (!data.access_token) return false;
      setAccessToken(data.access_token);
      return true;
    } catch {
      return false;
    }
  }, [apiUrl]);

  const getUser = useCallback(() => {
    const userStr = localStorage.getItem('user');
    if (!userStr) return null;
    try {
      return JSON.parse(userStr);
    } catch {
      return null;
    }
  }, []);

  const isAuthenticated = useCallback(() => {
    return !!getAccessToken();
  }, []);

  return { login, register, logout, refreshToken, getUser, isAuthenticated, loading, error };
}
