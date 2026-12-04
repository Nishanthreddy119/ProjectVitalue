// About Vitalue — information only.
//
// Reached from the Home screen. It explains what Vitalue is and nothing else: no
// sign-in, no sign-up, no guest route. Content is fetched from GET /about so it can be
// changed without shipping a new build; a bundled copy is used if the API is down.
import { useRouter } from 'expo-router';
import React, { useEffect, useState } from 'react';
import { ScrollView, StyleSheet, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { api, type AboutContent } from '../src/api';
import { Button, Wordmark } from '../src/components';
import { theme } from '../src/theme';

const FALLBACK: AboutContent = {
  name: 'Vitalue',
  tagline: 'Vital care, clear value.',
  summary:
    'Vitalue is an AI powered application that tells you what a medical procedure ' +
    'will actually cost you at a specific hospital of your choice, under your own ' +
    'insurance plan before you receive the care.',
  why: [
    'Hospitals in the U.S. are required by law to publish their medical procedure ' +
      'prices, but the files hold hundreds of thousands of billing codes and are ' +
      'unusable by patients.',
    'The published price is not your price: your deductible and coinsurance can ' +
      'change it.',
    'Every hospital names the insurers differently, so prices cannot be compared ' +
      'without reconciling them first.',
  ],
  how: [
    'Search in plain English — "MRI on my knee".',
    'Confirm the procedure yourself before any price is shown.',
    "Vitalue applies your insurance plan's deductible, co pay and out-of-pocket maximum.",
    'You get an honest estimated range, so you have a better understanding of the ' +
      'costs of your care.',
    'Compare the same prices across hospitals in the Chicagoland area.',
  ],
  privacy:
    'Vitalue does not store any medical records or personal information. Your ' +
    'account holds only your name and email address. All pricing data is public.',
  data_source: 'CMS Hospital Price Transparency machine-readable files',
  coverage: 'Diagnostic imaging at participating Chicagoland hospitals',
};

export default function About() {
  const router = useRouter();
  const [content, setContent] = useState<AboutContent>(FALLBACK);

  useEffect(() => {
    api.about().then(setContent).catch(() => setContent(FALLBACK));
  }, []);

  const goBack = () => {
    if (router.canGoBack()) router.back();
    else router.replace('/home');
  };

  return (
    <SafeAreaView style={styles.safe} edges={['top', 'bottom']}>
      <ScrollView contentContainerStyle={styles.scroll}>
        <View style={styles.header}>
          <Wordmark size={34} showPulse />
          <Text style={styles.tagline}>{content.tagline.toUpperCase()}</Text>
        </View>

        <Text style={styles.pageTitle}>About Us</Text>

        <Text style={styles.summary}>{content.summary}</Text>

        <Section title="Why it matters" items={content.why} />
        <Section title="How it works" items={content.how} />

        <View style={styles.privacyCard}>
          <Text style={styles.privacyTitle}>Your privacy</Text>
          <Text style={styles.privacyText}>{content.privacy}</Text>
        </View>

        <View style={styles.metaRow}>
          <Meta label="Data source" value={content.data_source} />
          <Meta label="Coverage" value={content.coverage} />
        </View>

        <Text style={styles.disclaimer}>
          Vitalue provides estimates only. It is not a bill, a guarantee of price, or a
          substitute for confirming costs with your provider or insurer.
        </Text>

        <View style={{ marginTop: theme.space(7) }}>
          <Button title="Back" variant="secondary" onPress={goBack} />
        </View>
      </ScrollView>
    </SafeAreaView>
  );
}

function Section({ title, items }: { title: string; items: string[] }) {
  return (
    <View style={styles.section}>
      <Text style={styles.sectionTitle}>{title}</Text>
      {items.map((item, i) => (
        <View key={i} style={styles.bulletRow}>
          <View style={styles.bullet}>
            <Text style={styles.bulletText}>{i + 1}</Text>
          </View>
          <Text style={styles.bulletBody}>{item}</Text>
        </View>
      ))}
    </View>
  );
}

function Meta({ label, value }: { label: string; value: string }) {
  return (
    <View style={{ flex: 1 }}>
      <Text style={styles.metaLabel}>{label.toUpperCase()}</Text>
      <Text style={styles.metaValue}>{value}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1, backgroundColor: theme.colors.bg },
  scroll: { padding: theme.space(6), paddingBottom: theme.space(10) },
  header: { alignItems: 'center', marginBottom: theme.space(6) },
  tagline: {
    color: theme.colors.textMuted,
    fontSize: theme.font.tiny,
    letterSpacing: 2,
    marginTop: theme.space(3),
  },
  pageTitle: {
    fontSize: theme.font.h1,
    fontWeight: '800',
    color: theme.colors.text,
    marginBottom: theme.space(4),
  },
  summary: {
    fontSize: theme.font.body + 2,
    lineHeight: 26,
    color: theme.colors.text,
    marginBottom: theme.space(7),
  },
  section: { marginBottom: theme.space(7) },
  sectionTitle: {
    fontSize: theme.font.h2,
    fontWeight: '700',
    color: theme.colors.text,
    marginBottom: theme.space(4),
  },
  bulletRow: { flexDirection: 'row', marginBottom: theme.space(3.5) },
  bullet: {
    width: 24,
    height: 24,
    borderRadius: 12,
    backgroundColor: theme.colors.purple,
    alignItems: 'center',
    justifyContent: 'center',
    marginRight: theme.space(3),
    marginTop: 2,
  },
  bulletText: { color: '#fff', fontSize: theme.font.tiny, fontWeight: '700' },
  bulletBody: {
    flex: 1,
    fontSize: theme.font.small + 1,
    lineHeight: 22,
    color: theme.colors.textMuted,
  },
  privacyCard: {
    backgroundColor: '#ECFDF5',
    borderColor: '#A7F3D0',
    borderWidth: 1,
    borderRadius: theme.radius.lg,
    padding: theme.space(5),
    marginBottom: theme.space(6),
  },
  privacyTitle: {
    fontSize: theme.font.body,
    fontWeight: '700',
    color: theme.colors.text,
    marginBottom: theme.space(2),
  },
  privacyText: { fontSize: theme.font.small, lineHeight: 21, color: '#065F46' },
  metaRow: { flexDirection: 'row', gap: theme.space(4), marginBottom: theme.space(7) },
  metaLabel: {
    fontSize: 10,
    letterSpacing: 1,
    color: theme.colors.textMuted,
    marginBottom: theme.space(1),
  },
  metaValue: { fontSize: theme.font.tiny + 1, color: theme.colors.text, lineHeight: 18 },
  disclaimer: {
    fontSize: theme.font.tiny,
    lineHeight: 17,
    color: theme.colors.textMuted,
    textAlign: 'center',
  },
});
