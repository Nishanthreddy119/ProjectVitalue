// Welcome / splash screen.
// Shows the wordmark briefly, then moves on: to the app if a session is already
// stored, otherwise straight to the sign-in screen.
import { useRouter } from 'expo-router';
import React, { useEffect, useRef } from 'react';
import { Animated, StatusBar, StyleSheet, Text, View } from 'react-native';
import { api, getToken } from '../src/api';
import { PulseRule } from '../src/components';
import { theme } from '../src/theme';

const SPLASH_MS = 1800;

export default function Splash() {
  const router = useRouter();
  const fade = useRef(new Animated.Value(0)).current;
  const lift = useRef(new Animated.Value(12)).current;

  useEffect(() => {
    Animated.parallel([
      Animated.timing(fade, { toValue: 1, duration: 600, useNativeDriver: true }),
      Animated.timing(lift, { toValue: 0, duration: 600, useNativeDriver: true }),
    ]).start();

    let cancelled = false;

    const go = async () => {
      // Work out where to send the user while the animation plays.
      let destination = '/login';
      try {
        const token = await getToken();
        if (token) {
          await api.me();           // token still valid?
          destination = '/home';
        }
      } catch {
        destination = '/login';     // expired or unreachable — start at sign in
      }

      await new Promise((r) => setTimeout(r, SPLASH_MS));
      if (!cancelled) router.replace(destination as any);
    };

    go();
    return () => {
      cancelled = true;
    };
  }, []);

  return (
    <View style={styles.container}>
      <StatusBar barStyle="light-content" />
      <Animated.View
        style={[styles.lockup, { opacity: fade, transform: [{ translateY: lift }] }]}
      >
        <Text style={styles.wordmark}>
          <Text style={{ color: theme.colors.purple }}>vital</Text>
          <Text style={{ color: theme.colors.teal }}>ue</Text>
        </Text>

        <View style={{ marginTop: theme.space(2) }}>
          <PulseRule width={230} strokeWidth={3.5} />
        </View>

        <Text style={styles.tagline}>VITAL CARE, CLEAR VALUE</Text>
      </Animated.View>
    </View>
  );
}

const styles = StyleSheet.create({
  container: {
    flex: 1,
    backgroundColor: theme.colors.navy,
    alignItems: 'center',
    justifyContent: 'center',
    padding: theme.space(6),
  },
  lockup: { alignItems: 'center' },
  wordmark: { fontSize: 56, fontWeight: '800', letterSpacing: -1, textAlign: 'center' },
  tagline: {
    color: theme.colors.textOnDarkMuted,
    fontSize: theme.font.small,
    letterSpacing: 3,
    textAlign: 'center',
    marginTop: theme.space(4),
  },
});
