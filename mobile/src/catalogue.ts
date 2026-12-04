// Client for the Sprint 2 catalogue and estimate endpoints.
//
// Kept in its own file rather than added to src/api.ts so that nothing in the Sprint 1
// authentication client has to change. It resolves the API host the same way api.ts
// does — from Expo's own host, so switching Wi-Fi networks needs no edit — but it
// derives that independently rather than importing an internal from api.ts.
import Constants from 'expo-constants';

export function baseUrl(): string {
  // In development the API runs on the same machine as the Metro bundler, which Expo
  // already told the app about. Deriving port 8000 from that host is what removed the
  // hardcoded LAN address that used to need editing on every network change.
  if (__DEV__) {
    const hostUri =
      Constants.expoConfig?.hostUri ??
      (Constants.expoConfig as any)?.developer?.host ??
      '';
    const host = hostUri.split(':')[0];
    if (host) return `http://${host}:8000`;
  }
  return 'http://localhost:8000';
}

async function get<T>(path: string): Promise<T> {
  const response = await fetch(`${baseUrl()}${path}`);
  if (!response.ok) throw new ApiError(response.status, await safeDetail(response));
  return (await response.json()) as T;
}

async function post<T>(path: string, body: unknown): Promise<T> {
  const response = await fetch(`${baseUrl()}${path}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  });
  if (!response.ok) throw new ApiError(response.status, await safeDetail(response));
  return (await response.json()) as T;
}

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

// The server returns {detail: "..."} for its own errors. Anything else — a proxy page,
// an empty body — must not crash the screen that is trying to show the message.
async function safeDetail(response: Response): Promise<string> {
  try {
    const body = await response.json();
    if (typeof body?.detail === 'string') return body.detail;
    if (Array.isArray(body?.detail) && body.detail[0]?.msg) return body.detail[0].msg;
  } catch {
    /* fall through */
  }
  return response.status === 404
    ? 'No published price for that combination.'
    : 'The server could not complete that request.';
}

// ----------------------------------------------------------------- types ------

export type Procedure = {
  code: string;
  code_type: string;
  name: string;
  plain_name: string;
  modality: string;
  body_part: string | null;
  contrast: string | null;
  hospital_count: number;
  // Seeded in migration 006 and sent with the procedure so free-text matching can
  // run on the device. Defaulted below for safety against an older server.
  aliases: string[];
};

export type Payer = {
  slug: string;
  canonical_name: string;
  payer_type: string;
  rate_count: number;
};

export type PresetPlan = {
  slug: string;
  name: string;
  description: string;
  deductible: string;
  coinsurance_rate: string;
  oop_max: string;
  copay: string | null;
};

export type Step = { label: string; detail: string; amount: string };

export type Source = {
  file: string;
  url: string;
  retrieved_on: string;
  plan_count: number;
  note: string;
};

export type HospitalEstimate = {
  hospital_slug: string;
  hospital_name: string;
  health_system: string;
  city: string;
  rate_low: string;
  rate_high: string;
  estimate_low: string;
  estimate_high: string;
  steps: Step[];
  source: Source;
};

export type EstimateResponse = {
  procedure_code: string;
  procedure_name: string;
  plain_name: string;
  payer_name: string;
  plan_name: string;
  results: HospitalEstimate[];
  cheapest_hospital_slug: string | null;
  disclaimer: string;
};

export type PlanInput = {
  preset?: string | null;
  deductible?: string;
  deductible_met?: string;
  coinsurance_rate?: string;
  oop_max?: string;
  oop_met?: string;
  copay?: string | null;
};

// ------------------------------------------------------------------ calls -----

export const catalogue = {
  // `aliases` is normalized here so a screen can always map over it, even against a
  // server that predates migration 006.
  procedures: async () =>
    (await get<Procedure[]>('/procedures')).map((p) => ({
      ...p,
      aliases: p.aliases ?? [],
    })),
  payers: () => get<Payer[]>('/payers'),
  plans: () => get<PresetPlan[]>('/plans'),

  estimate: (args: {
    procedure_code: string;
    payer_slug: string;
    hospital_slug?: string;
    plan: PlanInput;
  }) => post<EstimateResponse>('/estimate', args),
};

// ------------------------------------------------------------ formatting ------

/** Money for display. The server sends exact decimal strings; this never does
 *  arithmetic on them, only formats, so no precision is lost on the way to the screen. */
export function dollars(value: string | number, cents = false): string {
  const amount = typeof value === 'string' ? Number(value) : value;
  if (!Number.isFinite(amount)) return '—';
  return amount.toLocaleString('en-US', {
    style: 'currency',
    currency: 'USD',
    minimumFractionDigits: cents ? 2 : 0,
    maximumFractionDigits: cents ? 2 : 0,
  });
}

/** A range, collapsed to one figure when both ends agree. */
export function range(low: string, high: string, cents = false): string {
  return low === high
    ? dollars(low, cents)
    : `${dollars(low, cents)} – ${dollars(high, cents)}`;
}
