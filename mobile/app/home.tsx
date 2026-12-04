// Home — the hub once signed in.
//
// Sprint 1 left this deliberately bare: a greeting and a way out. Sprint 3 gives it
// the one thing the product is for, so the first screen after signing in answers
// "what can I do here?" rather than leaving the user to find out.
import { useRouter } from 'expo-router';
import React, { useEffect, useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { api, clearToken, type User } from '../src/api';
import { Button, Wordmark } from '../src/components';
import { theme } from '../src/theme';

export default function Home() {
  const router = useRouter();
  const [user, setUser] = useState<User | null>(null);

  useEffect(() => {
    // Signing in is mandatory, so a missing or expired session goes back to the start.
    api.me()
      .then(setUser)
      .catch(() => router.replace('/login'));
  }, []);

  const signOut = async () => {
    await clearToken();
    router.replace('/login');
  };

  return (
    <SafeAreaView style={styles.safe} edges={['top', 'bottom']}>
      <View style={styles.body}>
        <View>
          <Wordmark size={30} />
          <Text style={styles.greeting}>
            {user ? `Hello, ${user.first_name}` : ' '}
          </Text>
        </View>

        {/* The middle block carries the product's one action. */}
        <View style={styles.actions}>
          <Text style={styles.prompt}>
            Find out what a medical procedure will actually cost you, at Hospitals
            near you, using your Insurance Plan.
          </Text>
          <Button title="Begin" onPress={() => router.push('/search')} />
        </View>

        <Button title="Sign out" variant="secondary" onPress={signOut} />
      </View>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1, backgroundColor: theme.colors.bg },
  body: {
    flex: 1,
    justifyContent: 'space-between',
    padding: theme.space(6),
    paddingTop: theme.space(8),
    paddingBottom: theme.space(10),
  },
  greeting: {
    fontSize: theme.font.h1 - 4,
    fontWeight: '800',
    color: theme.colors.text,
    marginTop: theme.space(6),
  },
  actions: { gap: theme.space(5) },
  prompt: {
    fontSize: theme.font.h2,
    lineHeight: 30,
    fontWeight: '600',
    color: theme.colors.text,
    letterSpacing: -0.2,
  },
});
