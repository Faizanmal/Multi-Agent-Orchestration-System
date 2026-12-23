/**
 * Short-lived access token storage for the current page lifetime only.
 * Refresh credentials stay in an HttpOnly backend cookie.
 */
let accessToken: string | null = null;

export function getAccessToken(): string | null {
  return accessToken;
}

export function setAccessToken(token: string | null): void {
  accessToken = token;
}
