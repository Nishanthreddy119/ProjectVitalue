// The confirmation contract.
//
// No price is shown anywhere in Vitalue until the user has seen the exact procedure
// and said yes to it. This screen is where that happens, and it is why it exists as a
// screen rather than a line of small print under a search result.
//
// The reason is the same one that will govern the language model in A2: the system
// can be confident and wrong. A free-text matcher — and still more an LLM — can
// return a plausible code for the wrong study, and a confident wrong price about
// medical care is a genuinely harmful output. Making the user affirm the CPT code
// puts a human check between the matcher and the number, so the worst case is an
// extra tap rather than a misleading figure.
//
// The back control is defined in this file rather than imported, so the screen has no
// dependency on anything outside Sprint 3's original bundle.
import { useLocalSearchParams, useRouter } from 'expo-router';
import React, { useEffect, useState } from 'react';
import { ScrollView, StyleSheet, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';

import { BackLink } from '../src/back';
import { Button } from '../src/components';
import { catalogue, type Procedure } from '../src/catalogue';
import { theme } from '../src/theme';
import { Card, Loading, Pill, Problem, accent } from '../src/ui';

export default function Confirm() {
  const router = useRouter();
  const { code } = useLocalSearchParams<{ code: string }>();

  const [procedure, setProcedure] = useState<Procedure | null>(null);
  const [error, setError] = useState<string | null>(null);

  const back = () => {
    if (router.canGoBack()) router.back();
    else router.replace('/search');
  };

  const load = () => {
    setError(null);
    catalogue
      .procedures()
      .then((all) => {
        const found = all.find((p) => p.code === code);
        if (!found) setError(`No procedure with code ${code}.`);
        else setProcedure(found);
      })
      .catch((e) => setError(e.message ?? 'Could not reach the server.'));
  };

  useEffect(load, [code]);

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

  if (!procedure) {
    return (
      <SafeAreaView style={styles.safe} edges={['top', 'bottom']}>
        <View style={styles.scroll}>
          <BackLink fallback="/search" label="Back" />
          <Loading />
        </View>
      </SafeAreaView>
    );
  }

  const unpriced = procedure.hospital_count === 0;

  return (
    <SafeAreaView style={styles.safe} edges={['top', 'bottom']}>
      <ScrollView contentContainerStyle={styles.scroll}>
        <BackLink fallback="/search" label="Back" />

        <Text style={styles.title}>Confirm the Procedure?</Text>
        <Text style={styles.subtitle}>
          Prices differ sharply between similar studies, so Vitalue asks you to confirm
          before showing any figure.
        </Text>

        <Card>
          <Pill text={procedure.modality} />
          <Text style={styles.plain}>{procedure.plain_name}</Text>
          <Text style={styles.clinical}>{procedure.name}</Text>

          <View style={styles.facts}>
            <Fact label="Code" value={`${procedure.code_type} ${procedure.code}`} />
            {procedure.body_part ? (
              <Fact label="Area" value={procedure.body_part} />
            ) : null}
            {procedure.contrast ? (
              <Fact label="Contrast" value={contrastLabel(procedure.contrast)} />
            ) : null}
          </View>
        </Card>

        {unpriced ? (
          <Problem
            message={
              'No hospital in the current snapshot published a price for this ' +
              'procedure. That is a finding about price transparency compliance, ' +
              'not a problem with your search — but it means there is nothing to ' +
              'estimate here yet.'
            }
          />
        ) : (
          <Text style={styles.available}>
            Published by {procedure.hospital_count} hospital
            {procedure.hospital_count === 1 ? '' : 's'} in the snapshot.
          </Text>
        )}

        <View style={{ marginTop: theme.space(6) }}>
          <Button
            title={unpriced ? 'Choose a different procedure' : 'Yes, continue'}
            onPress={() =>
              unpriced
                ? back()
                : router.push({ pathname: '/plan', params: { code: procedure.code } })
            }
          />
        </View>
      </ScrollView>
    </SafeAreaView>
  );
}

function Fact({ label, value }: { label: string; value: string }) {
  return (
    <View style={styles.fact}>
      <Text style={styles.factLabel}>{label.toUpperCase()}</Text>
      <Text style={styles.factValue}>{value}</Text>
    </View>
  );
}

function contrastLabel(value: string): string {
  if (value === 'with') return 'With dye';
  if (value === 'without') return 'Without dye';
  if (value === 'both') return 'With and without dye';
  return value;
}

const styles = StyleSheet.create({
  safe: { flex: 1, backgroundColor: theme.colors.bg },
  scroll: {
    padding: theme.space(6),
    // Pushes the header and body clear of the status bar and the notch. The safe
    // area only guarantees the content is not clipped; it does not make it look
    // like it belongs on the page.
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
  plain: {
    fontSize: theme.font.h2,
    fontWeight: '800',
    color: theme.colors.text,
    marginTop: theme.space(3),
    marginBottom: theme.space(2),
  },
  clinical: {
    fontSize: theme.font.small,
    lineHeight: 21,
    color: theme.colors.textMuted,
  },
  facts: {
    flexDirection: 'row',
    gap: theme.space(5),
    marginTop: theme.space(5),
    paddingTop: theme.space(4),
    borderTopColor: accent.border,
    borderTopWidth: 1,
  },
  fact: { flex: 1 },
  factLabel: {
    fontSize: 10,
    letterSpacing: 1,
    color: theme.colors.textMuted,
    marginBottom: theme.space(1),
  },
  factValue: { fontSize: theme.font.small, color: theme.colors.text },
  available: {
    fontSize: theme.font.tiny,
    color: theme.colors.textMuted,
    textAlign: 'center',
    marginTop: theme.space(2),
  },
});
