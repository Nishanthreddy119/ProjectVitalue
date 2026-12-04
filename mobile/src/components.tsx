// Shared UI pieces so every screen looks like the same app.
import React from 'react';
import {
  ActivityIndicator,
  Pressable,
  StyleSheet,
  Text,
  TextInput,
  View,
  type TextInputProps,
} from 'react-native';
import Svg, { Path } from 'react-native-svg';
import { theme } from './theme';

/**
 * The heartbeat rule from the logo, drawn as a real vector path.
 *
 * It used to be approximated with two flat Views and a "⌃" character, which rendered
 * as two dashes and a caret rather than an ECG trace. This is the same geometry as the
 * SVG logo file, so the app and the brand assets now match exactly.
 */
export function PulseRule({
  width = 200,
  color = theme.colors.teal,
  strokeWidth = 3,
}: {
  width?: number;
  color?: string;
  strokeWidth?: number;
}) {
  const height = width * (28 / 240);
  return (
    <Svg width={width} height={height} viewBox="0 0 240 28" accessible={false}>
      <Path
        d="M0 14 H100 L106 14 L112 3 L120 25 L127 14 H240"
        stroke={color}
        strokeWidth={strokeWidth}
        strokeLinecap="round"
        strokeLinejoin="round"
        fill="none"
      />
    </Svg>
  );
}

/** The wordmark: "vital" in purple, "ue" in teal, optionally over the heartbeat rule
 *  and the tagline, which together make the full brand lockup. */
export function Wordmark({
  size = 40,
  showPulse = false,
  showTagline = false,
}: {
  size?: number;
  showPulse?: boolean;
  showTagline?: boolean;
}) {
  return (
    <View accessible accessibilityRole="image" accessibilityLabel="Vitalue"
          style={{ alignItems: 'center' }}>
      <Text style={{ fontSize: size, fontWeight: '800', letterSpacing: -0.5 }}>
        <Text style={{ color: theme.colors.purple }}>vital</Text>
        <Text style={{ color: theme.colors.teal }}>ue</Text>
      </Text>
      {showPulse ? (
        <View style={{ marginTop: size * 0.12 }}>
          <PulseRule width={size * 4.6} strokeWidth={Math.max(2, size * 0.07)} />
        </View>
      ) : null}
      {showTagline ? (
        <Text
          style={{
            color: theme.colors.textMuted,
            fontSize: theme.font.tiny,
            letterSpacing: 2.5,
            marginTop: size * 0.26,
          }}
        >
          VITAL CARE, CLEAR VALUE
        </Text>
      ) : null}
    </View>
  );
}

export function Field({
  label,
  error,
  style,
  ...props
}: TextInputProps & { label: string; error?: string }) {
  return (
    <View style={{ marginBottom: theme.space(4) }}>
      <Text style={styles.label}>{label}</Text>
      <TextInput
        placeholderTextColor={theme.colors.textMuted}
        accessibilityLabel={label}
        {...props}
        // After the spread, and merged rather than replaced, so a caller can restyle
        // the text (the reset-code field) without losing the border and padding.
        style={[styles.input, error ? styles.inputError : null, style]}
      />
      {error ? <Text style={styles.fieldError}>{error}</Text> : null}
    </View>
  );
}

export function Button({
  title,
  onPress,
  loading = false,
  variant = 'primary',
  disabled = false,
}: {
  title: string;
  onPress: () => void;
  loading?: boolean;
  variant?: 'primary' | 'secondary';
  disabled?: boolean;
}) {
  const isPrimary = variant === 'primary';
  return (
    <Pressable
      onPress={onPress}
      disabled={disabled || loading}
      accessibilityRole="button"
      accessibilityLabel={title}
      style={({ pressed }) => [
        styles.button,
        isPrimary ? styles.buttonPrimary : styles.buttonSecondary,
        (pressed || loading) && { opacity: 0.85 },
        (disabled || loading) && { opacity: 0.6 },
      ]}
    >
      {loading ? (
        <ActivityIndicator color={isPrimary ? '#fff' : theme.colors.purple} />
      ) : (
        <Text style={isPrimary ? styles.buttonTextPrimary : styles.buttonTextSecondary}>
          {title}
        </Text>
      )}
    </Pressable>
  );
}

/** Inline message banner — used for both errors and confirmations. */
export function Banner({ text, tone = 'error' }: { text: string; tone?: 'error' | 'success' }) {
  if (!text) return null;
  const isError = tone === 'error';
  return (
    <View
      accessibilityLiveRegion="polite"
      style={[
        styles.banner,
        { backgroundColor: isError ? '#FEF2F2' : '#ECFDF5',
          borderColor: isError ? '#FECACA' : '#A7F3D0' },
      ]}
    >
      <Text style={{ color: isError ? theme.colors.danger : theme.colors.success }}>
        {text}
      </Text>
    </View>
  );
}

export function Link({ title, onPress }: { title: string; onPress: () => void }) {
  return (
    <Pressable onPress={onPress} accessibilityRole="link" hitSlop={8}>
      <Text style={styles.link}>{title}</Text>
    </Pressable>
  );
}

const styles = StyleSheet.create({
  label: {
    fontSize: theme.font.small,
    fontWeight: '600',
    color: theme.colors.text,
    marginBottom: theme.space(1.5),
  },
  input: {
    borderWidth: 1,
    borderColor: theme.colors.border,
    borderRadius: theme.radius.md,
    paddingHorizontal: theme.space(4),
    paddingVertical: theme.space(3.5),
    fontSize: theme.font.body,
    color: theme.colors.text,
    backgroundColor: theme.colors.surface,
  },
  inputError: { borderColor: theme.colors.danger },
  fieldError: {
    color: theme.colors.danger,
    fontSize: theme.font.tiny,
    marginTop: theme.space(1),
  },
  button: {
    borderRadius: theme.radius.md,
    paddingVertical: theme.space(4),
    alignItems: 'center',
    justifyContent: 'center',
    minHeight: 52,
  },
  buttonPrimary: { backgroundColor: theme.colors.purple },
  buttonSecondary: {
    backgroundColor: 'transparent',
    borderWidth: 1.5,
    borderColor: theme.colors.purple,
  },
  buttonTextPrimary: { color: '#FFFFFF', fontSize: theme.font.body, fontWeight: '700' },
  buttonTextSecondary: {
    color: theme.colors.purple,
    fontSize: theme.font.body,
    fontWeight: '700',
  },
  banner: {
    borderWidth: 1,
    borderRadius: theme.radius.md,
    padding: theme.space(3.5),
    marginBottom: theme.space(4),
  },
  link: {
    color: theme.colors.purple,
    fontSize: theme.font.small,
    fontWeight: '600',
  },
});
