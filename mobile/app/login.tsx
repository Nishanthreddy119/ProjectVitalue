// Sign in — the first screen after the splash, and the app's signed-out root.
import { useLocalSearchParams, useRouter } from 'expo-router';
import React, { useState } from 'react';
import {
  KeyboardAvoidingView,
  Platform,
  ScrollView,
  StyleSheet,
  Text,
  View,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { ApiError, api, saveToken } from '../src/api';
import { Banner, Button, Field, Link, Wordmark } from '../src/components';
import { theme } from '../src/theme';

export default function Login() {
  const router = useRouter();
  // Set by the screens that hand off to this one: signup.tsx after a created
  // account, forgot-password.tsx after a completed reset.
  const params = useLocalSearchParams<{ created?: string; reset?: string }>();
  const notice =
    params.created === '1'
      ? 'Account created. Sign in to continue.'
      : params.reset === '1'
        ? 'Password updated. Sign in with your new password.'
        : '';
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [fieldErrors, setFieldErrors] = useState<{ email?: string; password?: string }>({});
  const [busy, setBusy] = useState(false);

  const validate = () => {
    const next: typeof fieldErrors = {};
    if (!email.trim()) next.email = 'Enter your email address.';
    else if (!/^\S+@\S+\.\S+$/.test(email.trim())) next.email = 'That email does not look right.';
    if (!password) next.password = 'Enter your password.';
    setFieldErrors(next);
    return Object.keys(next).length === 0;
  };

  const onSubmit = async () => {
    setError('');
    if (!validate()) return;
    setBusy(true);
    try {
      const res = await api.login(email.trim(), password);
      await saveToken(res.access_token);
      router.replace('/home');
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Could not sign in. Try again.');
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
            <Wordmark size={34} showPulse showTagline />
            <Text style={styles.title}>Welcome</Text>
          </View>

          {notice && !error ? <Banner text={notice} tone="success" /> : null}
          <Banner text={error} />

          <Field
            label="Email"
            value={email}
            onChangeText={setEmail}
            error={fieldErrors.email}
            placeholder="you@example.com"
            keyboardType="email-address"
            autoCapitalize="none"
            autoComplete="email"
            textContentType="emailAddress"
          />

          <Field
            label="Password"
            value={password}
            onChangeText={setPassword}
            error={fieldErrors.password}
            placeholder="Your password"
            secureTextEntry
            autoCapitalize="none"
            autoComplete="password"
            textContentType="password"
            onSubmitEditing={onSubmit}
            returnKeyType="go"
          />

          <View style={styles.forgotRow}>
            <Link title="Forgot Password?" onPress={() => router.push('/forgot-password')} />
          </View>

          <Button title="Sign In" onPress={onSubmit} loading={busy} />

          <View style={styles.footer}>
            <Text style={styles.footerText}>New to Vitalue? </Text>
            <Link title="Create Account" onPress={() => router.push('/signup')} />
          </View>

          <View style={styles.aboutRow}>
            <Link title="About Us" onPress={() => router.push('/about')} />
          </View>
        </ScrollView>
      </KeyboardAvoidingView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1, backgroundColor: theme.colors.bg },
  scroll: { padding: theme.space(6), paddingTop: theme.space(10) },
  header: { alignItems: 'center', marginBottom: theme.space(8) },
  title: {
    fontSize: theme.font.h1,
    fontWeight: '800',
    color: theme.colors.text,
    marginTop: theme.space(5),
  },
  forgotRow: { alignItems: 'flex-end', marginBottom: theme.space(6) },
  footer: {
    flexDirection: 'row',
    justifyContent: 'center',
    marginTop: theme.space(6),
  },
  aboutRow: { alignItems: 'center', marginTop: theme.space(4) },
  footerText: { color: theme.colors.textMuted, fontSize: theme.font.small },
});
