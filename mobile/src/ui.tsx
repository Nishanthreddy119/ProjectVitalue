// Small presentational pieces shared by the Sprint 3 screens.
//
// These are defined here rather than added to src/components.tsx so that nothing from
// Sprint 1 has to change. They use only the theme tokens the existing screens already
// use, plus a few local accents declared below.
import React from 'react';
import {
  ActivityIndicator,
  Pressable,
  StyleSheet,
  Text,
  TextInput,
  View,
  type ViewStyle,
} from 'react-native';

import { theme } from './theme';

// Local accents. Kept here rather than guessed at in the theme file so this bundle
// cannot break the Sprint 1 palette.
export const accent = {
  border: '#E2E8F0',
  card: '#FFFFFF',
  tint: '#F6F8FB',
  good: '#0F766E',
  goodBg: '#ECFDF5',
  goodBorder: '#A7F3D0',
  warnBg: '#FFF7ED',
  warnBorder: '#FED7AA',
  warn: '#9A3412',
};

/** A tappable card. The whole row is the target — a 44pt-plus hit area rather than a
 *  small chevron, which is the difference between usable and not on a phone. */
export function Card({
  children,
  onPress,
  selected,
  style,
}: {
  children: React.ReactNode;
  onPress?: () => void;
  selected?: boolean;
  style?: ViewStyle;
}) {
  const body = (
    <View
      style={[
        styles.card,
        selected && { borderColor: theme.colors.purple, borderWidth: 2 },
        style,
      ]}
    >
      {children}
    </View>
  );
  if (!onPress) return body;
  return (
    <Pressable
      onPress={onPress}
      accessibilityRole="button"
      style={({ pressed }) => (pressed ? { opacity: 0.65 } : undefined)}
    >
      {body}
    </Pressable>
  );
}

/** A labelled numeric input.
 *
 *  `keyboardType="decimal-pad"` rather than `numeric`, so iOS shows a pad with a
 *  decimal point and no return key to get stuck on. The prefix is rendered outside
 *  the input so the user never has to delete a dollar sign to type. */
export function MoneyField({
  label,
  hint,
  value,
  onChangeText,
  placeholder,
  prefix = '$',
  suffix,
}: {
  label: string;
  hint?: string;
  value: string;
  onChangeText: (text: string) => void;
  placeholder?: string;
  prefix?: string | null;
  suffix?: string;
}) {
  return (
    <View style={{ marginBottom: theme.space(5) }}>
      <Text style={styles.label}>{label}</Text>
      {hint ? <Text style={styles.hint}>{hint}</Text> : null}
      <View style={styles.inputRow}>
        {prefix ? <Text style={styles.affix}>{prefix}</Text> : null}
        <TextInput
          value={value}
          onChangeText={onChangeText}
          placeholder={placeholder}
          placeholderTextColor="#94A3B8"
          keyboardType="decimal-pad"
          inputMode="decimal"
          style={styles.input}
          accessibilityLabel={label}
        />
        {suffix ? <Text style={styles.affix}>{suffix}</Text> : null}
      </View>
    </View>
  );
}

export function Loading({ message = 'Loading…' }: { message?: string }) {
  return (
    <View style={styles.centre}>
      <ActivityIndicator color={theme.colors.purple} />
      <Text style={styles.centreText}>{message}</Text>
    </View>
  );
}

/** An error the user can act on, with a retry rather than a dead end. */
export function Problem({
  message,
  onRetry,
}: {
  message: string;
  onRetry?: () => void;
}) {
  return (
    <View style={styles.problem}>
      <Text style={styles.problemText}>{message}</Text>
      {onRetry ? (
        <Pressable onPress={onRetry} accessibilityRole="button">
          <Text style={styles.retry}>Try again</Text>
        </Pressable>
      ) : null}
    </View>
  );
}

/** The standing disclaimer. Rendered by every screen that shows a price — it is a
 *  product requirement, not a footer, and is deliberately not dismissible. */
export function Disclaimer({ text }: { text: string }) {
  return (
    <View style={styles.disclaimer}>
      <Text style={styles.disclaimerText}>{text}</Text>
    </View>
  );
}

export function Pill({ text, tone = 'neutral' }: { text: string; tone?: 'neutral' | 'good' }) {
  const good = tone === 'good';
  return (
    <View
      style={[
        styles.pill,
        good && { backgroundColor: accent.goodBg, borderColor: accent.goodBorder },
      ]}
    >
      <Text style={[styles.pillText, good && { color: accent.good }]}>{text}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  card: {
    backgroundColor: accent.card,
    borderColor: accent.border,
    borderWidth: 1,
    borderRadius: theme.radius.lg,
    padding: theme.space(5),
    marginBottom: theme.space(3),
  },
  label: {
    fontSize: theme.font.small,
    fontWeight: '700',
    color: theme.colors.text,
    marginBottom: theme.space(1),
  },
  hint: {
    fontSize: theme.font.tiny,
    lineHeight: 17,
    color: theme.colors.textMuted,
    marginBottom: theme.space(2),
  },
  inputRow: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: accent.card,
    borderColor: accent.border,
    borderWidth: 1,
    borderRadius: theme.radius.lg,
    paddingHorizontal: theme.space(4),
  },
  affix: { fontSize: theme.font.body, color: theme.colors.textMuted },
  input: {
    flex: 1,
    paddingVertical: theme.space(4),
    paddingHorizontal: theme.space(2),
    fontSize: theme.font.body,
    color: theme.colors.text,
  },
  centre: { alignItems: 'center', paddingVertical: theme.space(10) },
  centreText: {
    marginTop: theme.space(3),
    color: theme.colors.textMuted,
    fontSize: theme.font.small,
  },
  problem: {
    backgroundColor: accent.warnBg,
    borderColor: accent.warnBorder,
    borderWidth: 1,
    borderRadius: theme.radius.lg,
    padding: theme.space(5),
    marginBottom: theme.space(4),
  },
  problemText: { color: accent.warn, fontSize: theme.font.small, lineHeight: 21 },
  retry: {
    marginTop: theme.space(3),
    color: theme.colors.purple,
    fontWeight: '700',
    fontSize: theme.font.small,
  },
  disclaimer: {
    borderTopColor: accent.border,
    borderTopWidth: 1,
    paddingTop: theme.space(4),
    marginTop: theme.space(6),
  },
  disclaimerText: {
    fontSize: theme.font.tiny,
    lineHeight: 17,
    color: theme.colors.textMuted,
  },
  pill: {
    alignSelf: 'flex-start',
    backgroundColor: accent.tint,
    borderColor: accent.border,
    borderWidth: 1,
    borderRadius: 999,
    paddingHorizontal: theme.space(3),
    paddingVertical: theme.space(1),
  },
  pillText: {
    fontSize: theme.font.tiny,
    color: theme.colors.textMuted,
    fontWeight: '600',
  },
});
