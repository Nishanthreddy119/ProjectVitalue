// 
import { useLocalSearchParams, useRouter } from 'expo-router';
import React, { useEffect, useState } from 'react';
import { ScrollView, StyleSheet, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';

import { Button } from '../src/components';
import {
  catalogue, dollars, range, type EstimateResponse, type HospitalEstimate,
} from '../src/catalogue';
import { toPlanInput, usePlan } from '../src/plan-store';
import { BackLink } from '../src/back';
import { theme } from '../src/theme';
import { Disclaimer, Loading, Problem, accent } from '../src/ui';

export default function Estimate() {
  const router = useRouter();
  const { code, hospital } = useLocalSearchParams<{ code: string; hospital: string }>();
  const plan = usePlan();

  const [data, setData] = useState<EstimateResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = () => {
    setError(null);
    if (!plan.payerSlug) {
      setError('No insurer chosen. Go back and pick one.');
      return;
    }
    catalogue
      .estimate({
        procedure_code: String(code),
        payer_slug: plan.payerSlug,
        hospital_slug: String(hospital),
        plan: toPlanInput(plan),
      })
      .then(setData)
      .catch((e) => setError(e.message ?? 'Could not calculate an estimate.'));
  };

  useEffect(load, [code, hospital, plan.payerSlug]);

  if (error) {
    return (
      <SafeAreaView style={styles.safe} edges={['top', 'bottom']}>
        <ScrollView contentContainerStyle={styles.scroll}>
          <Problem message={error} onRetry={load} />
          <Button title="Back" variant="secondary" onPress={() => router.back()} />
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

  const result: HospitalEstimate = data.results[0];

  return (
    <SafeAreaView style={styles.safe} edges={['top', 'bottom']}>
      <ScrollView contentContainerStyle={styles.scroll}>
        <BackLink fallback="/compare" label="Back" />

        <Text style={styles.hospital}>{result.hospital_name}</Text>
        <Text style={styles.context}>
          {data.plain_name} · {data.payer_name} · {data.plan_name}
        </Text>

        {/* ------------------------------------------------------ the figure -- */}
        <View style={styles.headline}>
          <Text style={styles.headlineLabel}>YOU WOULD PAY</Text>
          <Text style={styles.headlineAmount}>
            {range(result.estimate_low, result.estimate_high, true)}
          </Text>
          <Text style={styles.headlineRate}>
            The hospital’s published rate is{' '}
            {range(result.rate_low, result.rate_high, true)}. The difference is what
            your insurer pays.
          </Text>
        </View>

        {/* -------------------------------------------------- the arithmetic -- */}
        <Text style={styles.section}>How this was worked out</Text>
        <Text style={styles.sectionHint}>
          Each line is one step of the calculation, in the order a claim is actually
          adjudicated.
        </Text>

        <View style={styles.steps}>
          {result.steps.map((step, index) => {
            const last = index === result.steps.length - 1;
            return (
              <View
                key={`${step.label}-${index}`}
                style={[styles.step, last && styles.stepFinal]}
              >
                <View style={styles.stepHead}>
                  <Text style={[styles.stepLabel, last && styles.stepLabelFinal]}>
                    {step.label}
                  </Text>
                  <Text style={[styles.stepAmount, last && styles.stepAmountFinal]}>
                    {dollars(step.amount, true)}
                  </Text>
                </View>
                <Text style={styles.stepDetail}>{step.detail}</Text>
              </View>
            );
          })}
        </View>

        <View style={{ marginTop: theme.space(6), gap: theme.space(3) }}>
          <Button
            title="Compare with other hospitals"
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
  hospital: {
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
  headline: {
    backgroundColor: accent.tint,
    borderColor: accent.border,
    borderWidth: 1,
    borderRadius: theme.radius.lg,
    padding: theme.space(6),
    marginBottom: theme.space(7),
  },
  headlineLabel: {
    fontSize: 10,
    letterSpacing: 2,
    color: theme.colors.textMuted,
    marginBottom: theme.space(2),
  },
  headlineAmount: {
    fontSize: 38,
    fontWeight: '800',
    color: theme.colors.text,
    marginBottom: theme.space(3),
  },
  headlineRate: {
    fontSize: theme.font.small,
    lineHeight: 21,
    color: theme.colors.textMuted,
  },
  section: {
    fontSize: theme.font.h2,
    fontWeight: '700',
    color: theme.colors.text,
    marginBottom: theme.space(2),
  },
  sectionHint: {
    fontSize: theme.font.tiny,
    lineHeight: 17,
    color: theme.colors.textMuted,
    marginBottom: theme.space(4),
  },
  steps: {
    backgroundColor: accent.card,
    borderColor: accent.border,
    borderWidth: 1,
    borderRadius: theme.radius.lg,
    overflow: 'hidden',
    marginBottom: theme.space(7),
  },
  step: {
    padding: theme.space(5),
    borderBottomColor: accent.border,
    borderBottomWidth: 1,
  },
  stepFinal: { backgroundColor: accent.tint, borderBottomWidth: 0 },
  stepHead: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'baseline',
    marginBottom: theme.space(2),
  },
  stepLabel: {
    fontSize: theme.font.small,
    fontWeight: '700',
    color: theme.colors.text,
    flex: 1,
  },
  stepLabelFinal: { fontSize: theme.font.body },
  stepAmount: {
    fontSize: theme.font.body,
    fontWeight: '700',
    color: theme.colors.text,
    marginLeft: theme.space(3),
  },
  stepAmountFinal: { fontSize: 22, color: theme.colors.purple },
  stepDetail: {
    fontSize: theme.font.tiny,
    lineHeight: 18,
    color: theme.colors.textMuted,
  },
  sourceLabel: {
    fontSize: 10,
    letterSpacing: 1,
    color: theme.colors.textMuted,
    marginBottom: theme.space(1),
  },
  sourceFile: {
    fontSize: theme.font.small,
    color: theme.colors.text,
    marginBottom: theme.space(4),
  },
  sourceRow: {
    flexDirection: 'row',
    gap: theme.space(4),
    marginBottom: theme.space(4),
  },
  sourceValue: { fontSize: theme.font.small, color: theme.colors.text },
  sourceNote: {
    fontSize: theme.font.tiny,
    lineHeight: 17,
    color: theme.colors.textMuted,
    marginBottom: theme.space(4),
  },
  sourceLink: {
    fontSize: theme.font.small,
    fontWeight: '700',
    color: theme.colors.purple,
  },
  ruleNote: {
    marginTop: theme.space(4),
    fontSize: theme.font.tiny,
    lineHeight: 17,
    color: theme.colors.textMuted,
  },
});
