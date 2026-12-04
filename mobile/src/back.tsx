// The back control, in one place.
//
// Lifted out of confirm.tsx so every screen after Home uses the same one: the same
// chevron, the same hit area, the same purple. A back button that moves or changes
// size between screens reads as a different control each time.
//
// `fallback` is where it goes when there is no history to pop — after a fast refresh
// in development, or on a deep link straight into a pushed screen. Without it
// `router.back()` silently does nothing and the user is stuck.
import { useRouter } from 'expo-router';
import React from 'react';
import { Pressable, StyleSheet, Text } from 'react-native';

import { theme } from './theme';

export function BackLink({
  fallback = '/home',
  label = 'Back',
}: {
  fallback?: string;
  label?: string;
}) {
  const router = useRouter();

  const onPress = () => {
    if (router.canGoBack()) router.back();
    else router.replace(fallback as never);
  };

  return (
    <Pressable
      onPress={onPress}
      accessibilityRole="button"
      accessibilityLabel={label}
      hitSlop={{ top: 14, bottom: 14, left: 18, right: 18 }}
      style={({ pressed }) => [styles.back, pressed && { opacity: 0.6 }]}
    >
      <Text style={styles.chevron}>‹</Text>
      <Text style={styles.label}>{label}</Text>
    </Pressable>
  );
}

const styles = StyleSheet.create({
  back: {
    flexDirection: 'row',
    alignItems: 'center',
    alignSelf: 'flex-start',
    paddingVertical: theme.space(2),
    marginBottom: theme.space(6),
  },
  chevron: {
    fontSize: 30,
    lineHeight: 32,
    color: theme.colors.purple,
    marginRight: theme.space(2),
    marginTop: -3,
  },
  label: {
    fontSize: theme.font.body,
    fontWeight: '600',
    color: theme.colors.purple,
  },
});
