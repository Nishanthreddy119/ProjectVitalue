// A5 — the same procedure, the same plan, three hospitals.
//
// This is the screen the product exists to produce. The claim in the proposal is that
// the same study under the same insurance costs wildly different amounts a few miles
// apart, and that patients cannot see this because the published files are unusable.
// Here it is, as one list.
//
// Ranked by the upper bound rather than the lower, matching the API. When someone is
// deciding where to have a scan, the number that should drive the decision is the
// worst case they might be billed, not the best case they might get.
import { useLocalSearchParams, useRouter } from 'expo-router';
import React, { useEffect, useState } from 'react';
import { ScrollView, StyleSheet, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';

import { Button } from '../src/components';
import {
  ApiError, catalogue, dollars, range, type EstimateResponse,
} from '../src/catalogue';
import { toPlanInput, usePlan } from '../src/plan-store';
import { BackLink } from '../src/back';
import { theme } from '../src/theme';
import { Card, Disclaimer, Loading, Pill, Problem, accent } from '../src/ui';

export default function Compare() {
  const router = useRouter();
  const { code } = useLocalSearchParams<{ code: string }>();
  const plan = usePlan();

  const [data, setData] = useState<EstimateResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = () => {
    setError(null);
    setData(null);
    if (!plan.payerSlug) {
      setError('No insurer chosen. Go back and pick one.');
      return;
    }
    catalogue
      .estimate({
        procedure_code: String(code),
        payer_slug: plan.payerSlug,
        plan: toPlanInput(plan),
      })
      .then(setData)
      .catch((e: ApiError) =>
        setError(e.message ?? 'Could not calculate an estimate.')
      );
  };

  useEffect(load, [code, plan.payerSlug, plan.presetSlug, plan.deductibleMet, plan.oopMet]);

  if (error) {
    return (
      <SafeAreaView style={styles.safe} edges={['top', 'bottom']}>
        <ScrollView contentContainerStyle={styles.scroll}>
          <Problem message={error} onRetry={load} />
          <Button
            title="Change my plan details"
            variant="secondary"
            onPress={() => router.back()}
          />
        </ScrollView>
      </SafeAreaView>
    );
  }

  if (!data) {
    return (
      <SafeAreaView style={styles.safe} edges={['top', 'bottom']}>
        <Loading message="Calculating…" />
      </SafeAreaView>
    );
  }

  return (
    <SafeAreaView style={styles.safe} edges={['top', 'bottom']}>
      <ScrollView contentContainerStyle={styles.scroll}>
        <BackLink fallback="/plan" label="Back" />

        <Text style={styles.eyebrow}>YOUR ESTIMATE</Text>
        <Text style={styles.title}>{data.plain_name}</Text>
        <Text style={styles.context}>
          {data.payer_name} · {data.plan_name}
        </Text>

        {data.results.map((result, index) => (
          <Card
            key={result.hospital_slug}
            onPress={() =>
              router.push({
                pathname: '/estimate',
                params: { code: String(code), hospital: result.hospital_slug },
              })
            }
          >
            <View style={styles.row}>
              <View style={{ flex: 1 }}>
                <Text style={styles.hospital}>{result.hospital_name}</Text>
                <Text style={styles.system}>
                  {result.health_system} · {result.city}
                </Text>
              </View>
              {index === 0 ? <Pill text="Lowest" tone="good" /> : null}
            </View>

            <Text style={styles.estimate}>
              {range(result.estimate_low, result.estimate_high)}
            </Text>
            <Text style={styles.estimateLabel}>what you would pay</Text>

            <View style={styles.footer}>
              <Text style={styles.rate}>
                Published rate {range(result.rate_low, result.rate_high)}
              </Text>
              <Text style={styles.more}>See the arithmetic →</Text>
            </View>
          </Card>
        ))}

        <Text style={styles.sourceNote}>
          Rates come from each hospital’s own machine-readable file, published under
          the CMS price transparency rule. Tap a hospital to see the step-by-step
          calculation.
        </Text>

        <View style={{ marginTop: theme.space(5), gap: theme.space(3) }}>
          <Button
            title="Change my plan details"
            variant="secondary"
            onPress={() => router.back()}
          />
        </View>

        <Disclaimer text={data.disclaimer} />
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
  eyebrow: {
    fontSize: theme.font.tiny,
    letterSpacing: 2,
    color: theme.colors.textMuted,
    marginBottom: theme.space(2),
  },
  title: {
    fontSize: theme.font.h1,
    fontWeight: '800',
    color: theme.colors.text,
    marginBottom: theme.space(1),
  },
  context: {
    fontSize: theme.font.small,
    color: theme.colors.textMuted,
    marginBottom: theme.space(6),
  },
  row: { flexDirection: 'row', alignItems: 'flex-start', gap: theme.space(3) },
  hospital: {
    fontSize: theme.font.body,
    fontWeight: '700',
    color: theme.colors.text,
    marginBottom: theme.space(1),
  },
  system: { fontSize: theme.font.tiny, color: theme.colors.textMuted },
  estimate: {
    fontSize: 28,
    fontWeight: '800',
    color: theme.colors.text,
    marginTop: theme.space(4),
  },
  estimateLabel: {
    fontSize: theme.font.tiny,
    color: theme.colors.textMuted,
    marginTop: theme.space(1),
  },
  footer: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginTop: theme.space(4),
    paddingTop: theme.space(3),
    borderTopColor: accent.border,
    borderTopWidth: 1,
  },
  rate: { fontSize: theme.font.tiny, color: theme.colors.textMuted },
  more: { fontSize: theme.font.tiny, color: theme.colors.purple, fontWeight: '700' },
  sourceNote: {
    marginTop: theme.space(4),
    fontSize: theme.font.tiny,
    lineHeight: 17,
    color: theme.colors.textMuted,
  },
});
