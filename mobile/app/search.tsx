// A1 — select a procedure.
//
// The control is a dropdown, but the matcher behind it is unchanged: the sheet
// carries a search field, and typing ranks the nine procedures against the alias
// table seeded in migration 006. "mri on my knee" still finds 73721. Keeping the
// ranking behind the dropdown is what stops the control change from deleting the
// free-text behaviour the project is built on.
//
// Nothing is priced from here. Choosing a procedure moves to the confirmation
// screen, which is where a human affirms the exact CPT code before any figure is
// shown.
import { useRouter } from 'expo-router';
import React, { useEffect, useState } from 'react';
import { ScrollView, StyleSheet, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';

import { BackLink } from '../src/back';
import { catalogue, type Procedure } from '../src/catalogue';
import { Dropdown, type Option } from '../src/dropdown';
import { theme } from '../src/theme';
import { Loading, Problem } from '../src/ui';

export default function Search() {
  const router = useRouter();
  const [procedures, setProcedures] = useState<Procedure[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [chosen, setChosen] = useState<string | null>(null);

  const load = () => {
    setError(null);
    setProcedures(null);
    catalogue
      .procedures()
      .then(setProcedures)
      .catch((e) => setError(e.message ?? 'Could not reach the server.'));
  };

  useEffect(load, []);

  const options: Option[] = (procedures ?? []).map((p) => ({
    key: p.code,
    label: p.plain_name,
    sublabel: p.name,
    meta:
      `${p.code_type} ${p.code} · ${p.modality}` +
      (p.hospital_count > 0
        ? ` · priced at ${p.hospital_count} hospital${
            p.hospital_count === 1 ? '' : 's'
          }`
        : ' · no published price yet'),
  }));

  return (
    <SafeAreaView style={styles.safe} edges={['top', 'bottom']}>
      <ScrollView contentContainerStyle={styles.scroll} keyboardShouldPersistTaps="handled">
        <BackLink fallback="/home" label="Back" />

        <Text style={styles.title}>Select Procedure</Text>
        <Text style={styles.subtitle}>
          Pick from the list, or type how you would say it — “MRI on my knee”,
          “chest x ray”.
        </Text>

        {error ? <Problem message={error} onRetry={load} /> : null}
        {!procedures && !error ? <Loading message="Loading procedures…" /> : null}

        {procedures ? (
          <Dropdown
            label="Procedure"
            placeholder="Choose a procedure"
            value={chosen}
            options={options}
            onSelect={(code) => {
              setChosen(code);
              router.push({ pathname: '/confirm', params: { code } });
            }}
            searchable
            searchPlaceholder="Search for a scan or test"
            filter={(opts, query) => rank(procedures, opts, query)}
            emptyText="Nothing matched. Clear the search to see all procedures."
          />
        ) : null}

        {procedures ? (
          <Text style={styles.footnote}>
            Vitalue covers {procedures.length} diagnostic imaging procedures at
            participating Chicagoland hospitals. Other procedures are out of scope
            for this release.
          </Text>
        ) : null}
      </ScrollView>
    </SafeAreaView>
  );
}

/** Rank procedures against free text, using the alias table from the API.
 *
 *  Scored rather than filtered, so "mri" puts all three MRI studies at the top
 *  instead of returning them in catalogue order. An exact alias beats a prefix
 *  beats a substring, and an all-words match scores separately so "knee mri" finds
 *  the alias "mri on my knee" even though neither is a substring of the other.
 *
 *  The scores are deliberately crude: the user confirms the choice on the next
 *  screen regardless, so ranking second-best first costs a glance, not a wrong
 *  price. */
function rank(procedures: Procedure[], options: Option[], query: string): Option[] {
  const text = query.trim().toLowerCase();
  if (!text) return options;

  const words = text.split(/\s+/).filter(Boolean);
  const byCode = new Map(procedures.map((p) => [p.code, p]));

  const scored = options.map((option) => {
    const p = byCode.get(option.key);
    const haystacks = p
      ? [
          p.plain_name.toLowerCase(),
          p.name.toLowerCase(),
          p.modality.toLowerCase(),
          (p.body_part ?? '').toLowerCase(),
          ...p.aliases.map((a) => a.toLowerCase()),
        ].filter(Boolean)
      : [option.label.toLowerCase()];

    let score = 0;
    if (option.key === text) score += 100;
    for (const hay of haystacks) {
      if (hay === text) score += 60;
      else if (hay.startsWith(text)) score += 30;
      else if (hay.includes(text)) score += 18;
      const hits = words.filter((word) => hay.includes(word)).length;
      if (hits === words.length && words.length > 1) score += 24;
      else score += hits * 4;
    }
    return { option, score };
  });

  return scored
    .filter((item) => item.score > 0)
    .sort((a, b) => b.score - a.score)
    .map((item) => item.option);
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
  footnote: {
    marginTop: theme.space(4),
    fontSize: theme.font.tiny,
    lineHeight: 17,
    color: theme.colors.textMuted,
  },
});
