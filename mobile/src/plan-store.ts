// What the user told us about their insurance, for the length of the session.
//
// Deliberately not a database and not a server-side record. The plan figures are
// financial details about a person, and the architectural decision recorded in the
// proposal is that Vitalue stores nothing about anyone beyond their name and email.
// Keeping these in memory means closing the app forgets them, which is the behaviour
// the privacy claim on the About screen promises.
//
// A tiny subscribe/notify store rather than React context: three screens need to read
// it and two need to write it, and threading a provider through expo-router's layouts
// is more moving parts than the problem deserves.
import { useEffect, useState } from 'react';

import type { PlanInput } from './catalogue';

export type PlanDraft = {
  payerSlug: string | null;
  payerName: string | null;
  presetSlug: string | null;
  presetName: string | null;
  // Held as strings because that is what the text inputs produce and what the API
  // expects. Converting to a number here would reintroduce the floating-point
  // rounding the backend went to some trouble to avoid.
  deductible: string;
  deductibleMet: string;
  coinsuranceRate: string;
  oopMax: string;
  oopMet: string;
};

export const EMPTY: PlanDraft = {
  payerSlug: null,
  payerName: null,
  presetSlug: null,
  presetName: null,
  deductible: '',
  deductibleMet: '',
  coinsuranceRate: '',
  oopMax: '',
  oopMet: '',
};

let current: PlanDraft = { ...EMPTY };
const listeners = new Set<(value: PlanDraft) => void>();

export function getPlan(): PlanDraft {
  return current;
}

export function setPlan(patch: Partial<PlanDraft>): void {
  current = { ...current, ...patch };
  listeners.forEach((listener) => listener(current));
}

export function resetPlan(): void {
  current = { ...EMPTY };
  listeners.forEach((listener) => listener(current));
}

export function usePlan(): PlanDraft {
  const [value, setValue] = useState(current);
  useEffect(() => {
    listeners.add(setValue);
    return () => {
      listeners.delete(setValue);
    };
  }, []);
  return value;
}

/** True once there is enough to ask the API for an estimate. */
export function isComplete(plan: PlanDraft): boolean {
  if (!plan.payerSlug) return false;
  if (plan.presetSlug) return true;
  return (
    plan.deductible.trim() !== '' &&
    plan.coinsuranceRate.trim() !== '' &&
    plan.oopMax.trim() !== ''
  );
}

/** Shape the draft into the request body the API expects.
 *
 *  Blank fields are omitted rather than sent as "0": omitted means "use the preset",
 *  whereas "0" means "my deductible really is zero", and the server treats them
 *  differently. Amounts already paid default to 0 because a blank there genuinely
 *  does mean nothing paid yet. */
export function toPlanInput(plan: PlanDraft): PlanInput {
  const body: PlanInput = {
    deductible_met: plan.deductibleMet.trim() || '0',
    oop_met: plan.oopMet.trim() || '0',
  };
  if (plan.presetSlug) body.preset = plan.presetSlug;
  if (plan.deductible.trim()) body.deductible = plan.deductible.trim();
  if (plan.coinsuranceRate.trim()) body.coinsurance_rate = plan.coinsuranceRate.trim();
  if (plan.oopMax.trim()) body.oop_max = plan.oopMax.trim();
  return body;
}

/** Accept "20", "20%" or "0.2" and return the fraction the API requires.
 *
 *  The server rejects a coinsurance rate above 1 rather than guessing, which is
 *  right for an API. On the screen, though, a user typing "20" plainly means 20%,
 *  and the app should understand that instead of showing them a validation error. */
export function toCoinsuranceFraction(input: string): string {
  const text = input.replace('%', '').trim();
  if (!text) return '';
  const value = Number(text);
  if (!Number.isFinite(value) || value < 0) return '';
  if (value > 1) return String(value / 100);
  return String(value);
}
