/**
 * Strict environment configuration reader (Principle VIII & X).
 * Never silently falls back to hardcoded localhost URLs when env vars are missing.
 */

export function getBackendUrl(): string {
  const url = process.env.BACKEND_URL;
  if (!url || !url.trim()) {
    throw new Error('[Frontend Config ERROR] Missing required environment variable: BACKEND_URL');
  }
  return url.trim().replace(/\/+$/, '');
}

export function getPublicApiUrl(): string {
  const url = process.env.NEXT_PUBLIC_API_URL;
  if (!url || !url.trim()) {
    throw new Error('[Frontend Config ERROR] Missing required environment variable: NEXT_PUBLIC_API_URL');
  }
  return url.trim().replace(/\/+$/, '');
}

export function getPublicWsUrl(): string {
  const url = process.env.NEXT_PUBLIC_WS_URL;
  if (!url || !url.trim()) {
    throw new Error('[Frontend Config ERROR] Missing required environment variable: NEXT_PUBLIC_WS_URL');
  }
  return url.trim().replace(/\/+$/, '');
}
