// A3 — select your insurance and your plan.
//
// Two dropdowns and one button. The insurer decides which negotiated rate applies;
// the plan decides how much of that rate you pay.
//
// "I don't know my plan" is a real option rather than a dead end: it uses the
// mid-range preset and says plainly, next to the result, that it did. An estimator
// that refuses to answer until the user produces their plan documents is an
// estimator nobody finishes — and the honest fallback is more useful than nothing,
// provided it is labelled.
//
// Nothing entered here leaves the device except inside the estimate request, and
// nothing is stored — see src/plan-store.ts.
import { useLocalSearchParams, useRouter } from 'expo-router';
import React, { useEffect, useState } from 'react';
import { ScrollView, StyleSheet, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';

import { BackLink } from '../src/back';
import { Button } from '../src/components';
import { catalogue, dollars, type Payer, type PresetPlan } from '../src/catalogue';
import { Dropdown, type Option } from '../src/dropdown';
import { setPlan, usePlan } from '../src/plan-store';
import { theme } from '../src/theme';
import { Loading, Problem, accent } from '../src/ui';

// The preset used when the user says they do not know their plan. Chosen because it
// is the middle of the three, so the estimate errs neither high nor low.
const UNKNOWN = 'unknown-plan';
const UNKNOWN_FALLBACK = 'standard-ppo';

export default function PlanScreen() {
  const router = useRouter();
  const { code } = useLocalSearchParams<{ code: string }>();
  const plan = usePlan();

  const [payers, setPayers] = useState<Payer[] | null>(null);
  const [presets, setPresets] = useState<PresetPlan[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [planChoice, setPlanChoice] = useState<string | null>(null);

  const load = () => {
    setError(null);
    Promise.all([catalogue.payers(), catalogue.plans()])
      .then(([p, pl]) => {
        setPayers(p);
        setPresets(pl);
      })
      .catch((e) => setError(e.message ?? 'Could not reach the server.'));
  };

  useEffect(load, []);

  if (error) {
    return (
      <SafeAreaView style={styles.safe} edges={['top', 'bottom']}>
        <View style={styles.scroll}>
          <BackLink fallback="/search" label="Back" />
          <Problem message={error} onRetry={load} />
        </View>
      </SafeAreaView>
    );
  }

  if (!payers || !presets) {
    return (
      <SafeAreaView style={styles.safe} edges={['top', 'bottom']}>
        <View style={styles.scroll}>
          <BackLink fallback="/search" label="Back" />
          <Loading message="Loading plans…" />
        </View>
      </SafeAreaView>
    );
  }

  const payerOptions: Option[] = payers.map((p) => ({
    key: p.slug,
    label: p.canonical_name,
    meta: `${p.rate_count} published rate${p.rate_count === 1 ? '' : 's'} in the snapshot`,
  }));

  const planOptions: Option[] = [
    ...presets.map((p) => ({
      key: p.slug,
      label: p.name,
      sublabel: p.description,
      meta:
        `${dollars(p.deductible)} deductible · ` +
        `${Math.round(Number(p.coinsurance_rate) * 100)}% coinsurance · ` +
        `${dollars(p.oop_max)} out-of-pocket maximum`,
    })),
    {
      key: UNKNOWN,
      label: "I don't know my plan",
      sublabel:
        'Use a typical employer plan. The estimate will say that it did, so you ' +
        'know it is a guide rather than your own figures.',
    },
  ];

  const choosePlan = (key: string) => {
    setPlanChoice(key);
    if (key === UNKNOWN) {
      const fallback = presets.find((p) => p.slug === UNKNOWN_FALLBACK) ?? presets[0];
      setPlan({
        presetSlug: fallback.slug,
        presetName: 'Typical plan (estimated)',
        deductible: '',
        coinsuranceRate: '',
        oopMax: '',
      });
    } else {
      const picked = presets.find((p) => p.slug === key)!;
      setPlan({
        presetSlug: picked.slug,
        presetName: picked.name,
        deductible: '',
        coinsuranceRate: '',
        oopMax: '',
      });
    }
  };

  const ready = Boolean(plan.payerSlug && planChoice);

  return (
    <SafeAreaView style={styles.safe} edges={['top', 'bottom']}>
      <ScrollView contentContainerStyle={styles.scroll} keyboardShouldPersistTaps="handled">
        <BackLink fallback="/search" label="Back" />

        <Text style={styles.title}>Select your insurance</Text>
        <Text style={styles.subtitle}>
          The hospital’s published price is what your insurer pays. What you pay
          depends on your plan.
        </Text>

        <Dropdown
          label="Insurer"
          placeholder="Choose your insurer"
          value={plan.payerSlug}
          options={payerOptions}
          onSelect={(slug) => {
            const payer = payers.find((p) => p.slug === slug)!;
            setPlan({ payerSlug: payer.slug, payerName: payer.canonical_name });
          }}
        />

        <Text style={[styles.title, { marginTop: theme.space(5) }]}>
          Select your plan
        </Text>

        <Dropdown
          label="Plan"
          placeholder="Choose your plan"
          value={planChoice}
          options={planOptions}
          onSelect={choosePlan}
        />

        {planChoice === UNKNOWN ? (
          <View style={styles.note}>
            <Text style={styles.noteText}>
              Using a typical employer plan: $1,500 deductible, 20% coinsurance,
              $5,000 out-of-pocket maximum. Your own figures will differ.
            </Text>
          </View>
        ) : null}

        <View style={{ marginTop: theme.space(6) }}>
          <Button
            title={ready ? 'See Estimate' : 'Choose an insurer and a plan'}
            onPress={() => {
              if (!ready) return;
              router.push({ pathname: '/compare', params: { code } });
            }}
          />
          {!ready ? (
            <Text style={styles.blocked}>
              {!plan.payerSlug
                ? 'Pick your insurer to continue.'
                : 'Pick a plan to continue.'}
            </Text>
          ) : null}
        </View>

        <Text style={styles.privacy}>
          These details are used to calculate your estimate and are not saved.
          Closing the app forgets them.
        </Text>
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1, backgroundColor: theme.colors.bg },
  scroll: {
    padding: theme.space(6),
    paddingTop: theme.space(10),
    paddingBottom: theme.space(10),
  },
  title: {
    fontSize: theme.font.h1,
    fontWeight: '800',
    color: theme.colors.text,
    letterSpacing: -0.4,
    marginBottom: theme.space(3),
  },
  subtitle: {
    fontSize: theme.font.small,
    lineHeight: 21,
    color: theme.colors.textMuted,
    marginBottom: theme.space(6),
  },
  note: {
    backgroundColor: accent.tint,
    borderColor: accent.border,
    borderWidth: 1,
    borderRadius: theme.radius.lg,
    padding: theme.space(4),
    marginTop: -theme.space(2),
  },
  noteText: {
    fontSize: theme.font.small,
    lineHeight: 20,
    color: theme.colors.textMuted,
  },
  blocked: {
    marginTop: theme.space(3),
    fontSize: theme.font.tiny,
    color: theme.colors.textMuted,
    textAlign: 'center',
  },
  privacy: {
    marginTop: theme.space(6),
    fontSize: theme.font.tiny,
    lineHeight: 17,
    color: theme.colors.textMuted,
    textAlign: 'center',
  },
});
