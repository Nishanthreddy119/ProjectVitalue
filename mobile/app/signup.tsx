// Create account.
import { useRouter } from 'expo-router';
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
import { ApiError, api } from '../src/api';
import { Banner, Button, Field, Link, Wordmark } from '../src/components';
import { theme } from '../src/theme';

const MIN_PASSWORD = 10;

export default function Signup() {
  const router = useRouter();
  const [firstName, setFirstName] = useState('');
  const [lastName, setLastName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [confirm, setConfirm] = useState('');
  const [error, setError] = useState('');
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);

  const validate = () => {
    const next: Record<string, string> = {};
    if (!firstName.trim()) next.firstName = 'Enter your first name.';
    if (!lastName.trim()) next.lastName = 'Enter your last name.';

    if (!email.trim()) next.email = 'Enter your email address.';
    else if (!/^\S+@\S+\.\S+$/.test(email.trim())) next.email = 'That email does not look right.';

    if (!password) next.password = 'Choose a password.';
    else if (password.length < MIN_PASSWORD)
      next.password = `Use at least ${MIN_PASSWORD} characters.`;
    else if (/^[a-zA-Z]+$/.test(password) || /^\d+$/.test(password))
      next.password = 'Mix letters with numbers or symbols.';

    if (confirm !== password) next.confirm = 'Passwords do not match.';

    setFieldErrors(next);
    return Object.keys(next).length === 0;
  };

  const onSubmit = async () => {
    setError('');
    if (!validate()) return;
    setBusy(true);
    try {
      await api.signup({
        firstName: firstName.trim(),
        lastName: lastName.trim(),
        email: email.trim(),
        password,
      });
      
      router.replace({ pathname: '/login', params: { created: '1' } } as any);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Could not create your account.');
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
            <Wordmark size={34} />
            <Text style={styles.title}>Create your account</Text>
          </View>

          <Banner text={error} />

          <Field
            label="First name"
            value={firstName}
            onChangeText={setFirstName}
            error={fieldErrors.firstName}
            placeholder="First name"
            autoCapitalize="words"
            autoComplete="given-name"
            textContentType="givenName"
          />

          <Field
            label="Last name"
            value={lastName}
            onChangeText={setLastName}
            error={fieldErrors.lastName}
            placeholder="Last name"
            autoCapitalize="words"
            autoComplete="family-name"
            textContentType="familyName"
          />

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
            placeholder={`At least ${MIN_PASSWORD} characters`}
            secureTextEntry
            autoCapitalize="none"
            textContentType="newPassword"
          />

          <Field
            label="Confirm password"
            value={confirm}
            onChangeText={setConfirm}
            error={fieldErrors.confirm}
            placeholder="Type it again"
            secureTextEntry
            autoCapitalize="none"
            textContentType="newPassword"
            onSubmitEditing={onSubmit}
            returnKeyType="go"
          />

          <Button title="Create Account" onPress={onSubmit} loading={busy} />

          <View style={styles.footer}>
            <Text style={styles.footerText}>Already have an Account? </Text>
            <Link title="Sign In" onPress={() => router.push('/login')} />
          </View>
        </ScrollView>
      </KeyboardAvoidingView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1, backgroundColor: theme.colors.bg },
  scroll: { padding: theme.space(6), paddingTop: theme.space(8) },
  header: { alignItems: 'center', marginBottom: theme.space(7) },
  title: {
    fontSize: theme.font.h1 - 4,
    fontWeight: '800',
    color: theme.colors.text,
    marginTop: theme.space(5),
    textAlign: 'center',
  },
  footer: { flexDirection: 'row', justifyContent: 'center', marginTop: theme.space(6) },
  footerText: { color: theme.colors.textMuted, fontSize: theme.font.small },
});
