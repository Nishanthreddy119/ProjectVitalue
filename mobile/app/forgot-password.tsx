// Forgot password — two steps in one screen.
// Step 1: ask for the email. Step 2: enter the six-digit code from the email and a
// new password.
//
// The screen can also be opened directly by the link in the reset email
// (vitalue://forgot-password?email=...&code=...). expo-router maps that to this route
// and hands the values over as search params, so both fields arrive filled in.
import { useLocalSearchParams, useRouter } from 'expo-router';
import React, { useEffect, useState } from 'react';
import {
  KeyboardAvoidingView,
  Platform,
  ScrollView,
  StyleSheet,
  Text,
  View,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { ApiError, api } from '../src/api';
import { Banner, Button, Field, Link, Wordmark } from '../src/components';
import { theme } from '../src/theme';

const MIN_PASSWORD = 10;
const CODE_LENGTH = 6;

export default function ForgotPassword() {
  const router = useRouter();
  const params = useLocalSearchParams<{ email?: string; code?: string }>();

  const [step, setStep] = useState<'request' | 'reset'>('request');

  const [email, setEmail] = useState('');
  const [code, setCode] = useState('');
  const [password, setPassword] = useState('');
  const [confirm, setConfirm] = useState('');

  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);

  // Arrived from the link in the email: skip straight to step 2.
  useEffect(() => {
    if (params.email) setEmail(String(params.email));
    if (params.code) {
      setCode(String(params.code).replace(/\D/g, '').slice(0, CODE_LENGTH));
      setStep('reset');
    }
  }, [params.email, params.code]);

  const requestCode = async () => {
    setError('');
    if (!/^\S+@\S+\.\S+$/.test(email.trim())) {
      setFieldErrors({ email: 'Enter a valid email address.' });
      return;
    }
    setFieldErrors({});
    setBusy(true);
    try {
      const res = await api.forgotPassword(email.trim());
      setNotice(res.message);
      // Only arrives when the server has no mail account configured.
      if (res.dev_reset_code) setCode(res.dev_reset_code);
      setStep('reset');
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Could not send a reset code.');
    } finally {
      setBusy(false);
    }
  };

  const submitReset = async () => {
    setError('');
    const next: Record<string, string> = {};
    if (code.trim().length !== CODE_LENGTH)
      next.code = `Enter the ${CODE_LENGTH}-digit code from your email.`;
    if (password.length < MIN_PASSWORD) next.password = `Use at least ${MIN_PASSWORD} characters.`;
    else if (/^[a-zA-Z]+$/.test(password) || /^\d+$/.test(password))
      next.password = 'Mix letters with numbers or symbols.';
    if (confirm !== password) next.confirm = 'Passwords do not match.';
    setFieldErrors(next);
    if (Object.keys(next).length) return;

    setBusy(true);
    try {
      await api.resetPassword(email.trim(), code.trim(), password);
      router.replace({ pathname: '/login', params: { reset: '1' } } as any);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Could not reset your password.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <SafeAreaView style={styles.safe} edges={['top', 'bottom']}>
      <KeyboardAvoidingView
        style={{ flex: 1 }}
        behavior={Platform.OS === 'ios' ? 'padding' : undefined}
      >
        <ScrollView contentContainerStyle={styles.scroll} keyboardShouldPersistTaps="handled">
          <View style={styles.header}>
            <Wordmark size={30} />
            <Text style={styles.title}>
              {step === 'request' ? 'Reset your password' : 'Choose a new password'}
            </Text>
            <Text style={styles.subtitle}>
              {step === 'request'
                ? "Enter your email and we'll send you a six-digit code."
                : `We emailed a ${CODE_LENGTH}-digit code to ${email}. It expires in 15 minutes.`}
            </Text>
          </View>

          <Banner text={error} />
          {notice ? <Banner text={notice} tone="success" /> : null}

          {step === 'request' ? (
            <>
              <Field
                label="Email"
                value={email}
                onChangeText={setEmail}
                error={fieldErrors.email}
                placeholder="you@example.com"
                keyboardType="email-address"
                autoCapitalize="none"
                autoComplete="email"
                onSubmitEditing={requestCode}
                returnKeyType="go"
              />
              <Button title="Send reset code" onPress={requestCode} loading={busy} />
            </>
          ) : (
            <>
              <Field
                label="Reset code"
                value={code}
                onChangeText={(t) => setCode(t.replace(/\D/g, '').slice(0, CODE_LENGTH))}
                error={fieldErrors.code}
                placeholder="000000"
                keyboardType="number-pad"
                maxLength={CODE_LENGTH}
                autoCapitalize="none"
                autoCorrect={false}
                textContentType="oneTimeCode"
                style={styles.codeInput}
              />
              <Field
                label="New password"
                value={password}
                onChangeText={setPassword}
                error={fieldErrors.password}
                placeholder={`At least ${MIN_PASSWORD} characters`}
                secureTextEntry
                autoCapitalize="none"
                textContentType="newPassword"
              />
              <Field
                label="Confirm new password"
                value={confirm}
                onChangeText={setConfirm}
                error={fieldErrors.confirm}
                placeholder="Type it again"
                secureTextEntry
                autoCapitalize="none"
                onSubmitEditing={submitReset}
                returnKeyType="go"
              />
              <Button title="Update password" onPress={submitReset} loading={busy} />

              <View style={{ alignItems: 'center', marginTop: theme.space(5) }}>
                <Link
                  title="Send a new code"
                  onPress={() => {
                    setStep('request');
                    setNotice('');
                    setError('');
                    setCode('');
                  }}
                />
              </View>
            </>
          )}

          <View style={{ alignItems: 'center', marginTop: theme.space(8) }}>
            <Link title="Back to Sign In" onPress={() => router.replace('/login')} />
          </View>
        </ScrollView>
      </KeyboardAvoidingView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1, backgroundColor: theme.colors.bg },
  scroll: { padding: theme.space(6), paddingTop: theme.space(10) },
  header: { alignItems: 'center', marginBottom: theme.space(7) },
  title: {
    fontSize: theme.font.h1 - 6,
    fontWeight: '800',
    color: theme.colors.text,
    marginTop: theme.space(5),
    textAlign: 'center',
  },
  subtitle: {
    fontSize: theme.font.small,
    color: theme.colors.textMuted,
    marginTop: theme.space(2),
    textAlign: 'center',
    paddingHorizontal: theme.space(3),
  },
  codeInput: {
    fontSize: 26,
    letterSpacing: 10,
    textAlign: 'center',
    fontWeight: '700',
  },
});
