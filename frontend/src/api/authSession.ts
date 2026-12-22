import axios from 'axios';

export const loginErrorMessage = (error: unknown) => {
  if (!axios.isAxiosError(error) || error.response?.status !== 429) {
    return 'Не удалось войти. Проверьте почту и пароль и повторите попытку.';
  }

  const retryAfter = error.response.headers['retry-after'];
  const seconds =
    typeof retryAfter === 'string' && /^\d+$/.test(retryAfter) ? Number(retryAfter) : 0;
  return Number.isSafeInteger(seconds) && seconds > 0
    ? `Слишком много попыток входа. Повторите через ${seconds} сек.`
    : 'Слишком много попыток входа. Повторите позже.';
};

interface TokenPair {
  access_token: string;
  refresh_token: string;
  expires_in: number;
}

const transport = axios.create({ baseURL: import.meta.env.VITE_API_BASE_URL });
const listeners = new Set<() => void>();
let session: { tokens: TokenPair; expiresAt: number } | null = null;
let pendingRefresh: Promise<string | undefined> | undefined;

const setSession = (tokens: TokenPair | null) => {
  session = tokens ? { tokens, expiresAt: Date.now() + tokens.expires_in * 1000 } : null;
  listeners.forEach((listener) => listener());
};

export const authSession = {
  subscribe: (listener: () => void) => {
    listeners.add(listener);
    return () => listeners.delete(listener);
  },

  isSignedIn: () => session !== null,

  login: async (email: string, password: string) => {
    const form = new URLSearchParams({ username: email, password });
    const { data } = await transport.post<TokenPair>('/api/auth/login', form);
    setSession(data);
  },

  logout: async () => {
    const refresh = session?.tokens.refresh_token;
    setSession(null);
    if (refresh) await transport.post('/api/auth/logout', { refresh_token: refresh });
  },

  clearIfCurrent: (authorization: unknown) => {
    if (session && authorization === `Bearer ${session.tokens.access_token}`) setSession(null);
  },

  accessToken: async () => {
    const current = session;
    if (!current) return;
    if (current.expiresAt - Date.now() > 30_000) return current.tokens.access_token;

    pendingRefresh ??= transport
      .post<TokenPair>('/api/auth/refresh', { refresh_token: current.tokens.refresh_token })
      .then(({ data }) => {
        if (session !== current) return;
        setSession(data);
        return data.access_token;
      })
      .catch(() => {
        if (session === current) setSession(null);
        return undefined;
      })
      .finally(() => {
        pendingRefresh = undefined;
      });

    return pendingRefresh;
  },
};
