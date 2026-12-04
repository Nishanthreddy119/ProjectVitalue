// Typed client for the Vitalue API.
//
// Where the server lives
// ----------------------
// During development the phone has to reach the laptop by its address on the local
// network, and that address changes every time you join a different Wi-Fi. Rather than
// writing it into app.json by hand each time, we ask Expo: the dev server already told
// the phone which host it was served from, and the API runs on the same machine. So we
// take that host and swap the port.
//
// Production builds have no dev server, so they fall back to expo.extra.apiUrl.
import Constants from 'expo-constants';
import * as SecureStore from 'expo-secure-store';

const TOKEN_KEY = 'vitalue.access_token';

function resolveBaseUrl(): string {
  const extra = (Constants.expoConfig?.extra ?? {}) as {
    apiUrl?: string;
    apiPort?: number;
  };
  const port = extra.apiPort ?? 8000;

  if (__DEV__) {
    // e.g. "192.168.1.42:8081" (Expo SDK 49+), or the older debuggerHost field.
    const hostUri =
      Constants.expoConfig?.hostUri ??
      (Constants as any).expoGoConfig?.debuggerHost ??
      (Constants as any).manifest2?.extra?.expoGo?.debuggerHost;

    const host = typeof hostUri === 'string' ? hostUri.split(':')[0] : null;

    // A tunnel gives a *.exp.direct hostname, which does not host our API — fall
    // through to the configured URL in that case.
    if (host && /^\d+\.\d+\.\d+\.\d+$/.test(host)) {
      return `http://${host}:${port}`;
    }
  }

  return extra.apiUrl ?? `http://localhost:${port}`;
}

const BASE_URL: string = resolveBaseUrl();

/** Shown on the sign-in screen in development so the target is never a mystery. */
export const apiTarget = BASE_URL;

export type User = {
  id: number;
  email: string;
  first_name: string;
  last_name: string;
  display_name: string | null;
  role: 'patient' | 'admin';
};

export type TokenResponse = {
  access_token: string;
  token_type: string;
  expires_in: number;
  user: User;
};

export type AboutContent = {
  name: string;
  tagline: string;
  summary: string;
  why: string[];
  how: string[];
  privacy: string;
  data_source: string;
  coverage: string;
};

/** Error carrying the HTTP status plus a message safe to show the user. */
export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
    this.name = 'ApiError';
  }
}

async function request<T>(
  path: string,
  options: { method?: string; body?: unknown; auth?: boolean } = {},
): Promise<T> {
  const { method = 'GET', body, auth = false } = options;
  const headers: Record<string, string> = { 'Content-Type': 'application/json' };

  if (auth) {
    const token = await getToken();
    if (token) headers.Authorization = `Bearer ${token}`;
  }

  let response: Response;
  try {
    response = await fetch(`${BASE_URL}${path}`, {
      method,
      headers,
      body: body ? JSON.stringify(body) : undefined,
    });
  } catch {
    throw new ApiError(
      0,
      __DEV__
        ? `Cannot reach the server at ${BASE_URL}. Is it running?`
        : 'Cannot reach the server. Check your connection.',
    );
  }

  if (!response.ok) {
    let message = 'Something went wrong. Please try again.';
    try {
      const data = await response.json();
      if (typeof data.detail === 'string') message = data.detail;
      else if (Array.isArray(data.detail) && data.detail[0]?.msg) {
        message = data.detail[0].msg;
      }
    } catch {
      /* keep the fallback message */
    }
    throw new ApiError(response.status, message);
  }

  return (await response.json()) as T;
}

// ---------- session storage ----------------------------------------------------

export async function saveToken(token: string) {
  await SecureStore.setItemAsync(TOKEN_KEY, token);
}

export async function getToken(): Promise<string | null> {
  return SecureStore.getItemAsync(TOKEN_KEY);
}

export async function clearToken() {
  await SecureStore.deleteItemAsync(TOKEN_KEY);
}

// ---------- endpoints ------------------------------------------------------------

export const api = {
  signup: (input: {
    firstName: string;
    lastName: string;
    email: string;
    password: string;
  }) =>
    request<TokenResponse>('/auth/signup', {
      method: 'POST',
      body: {
        email: input.email,
        password: input.password,
        first_name: input.firstName,
        last_name: input.lastName,
      },
    }),

  login: (email: string, password: string) =>
    request<TokenResponse>('/auth/login', {
      method: 'POST',
      body: { email, password },
    }),

  forgotPassword: (email: string) =>
    request<{ message: string; dev_reset_code: string | null }>(
      '/auth/forgot-password',
      { method: 'POST', body: { email } },
    ),

  resetPassword: (email: string, code: string, newPassword: string) =>
    request<{ message: string }>('/auth/reset-password', {
      method: 'POST',
      body: { email, code, new_password: newPassword },
    }),

  me: () => request<User>('/auth/me', { auth: true }),

  about: () => request<AboutContent>('/about'),

  health: () => request<{ status: string }>('/health'),
};
