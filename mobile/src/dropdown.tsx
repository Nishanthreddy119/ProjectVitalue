// A dropdown, built from React Native primitives.
//
// No new dependency: this is a Pressable that opens a Modal, both of which ship with
// React Native. Adding @react-native-picker/picker would mean another npm install,
// and installs on this project have a poor record.
//
// The optional search field inside the sheet is what lets a dropdown replace a
// searchable list without losing the search: the list is still ranked by whatever
// matcher the caller supplies, so free-text matching against the alias table keeps
// working behind a dropdown-shaped control.
import React, { useMemo, useState } from 'react';
import {
  Modal,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  View,
} from 'react-native';

import { theme } from './theme';
import { accent } from './ui';

export type Option = {
  key: string;
  label: string;
  sublabel?: string;
  meta?: string;
  disabled?: boolean;
};

export function Dropdown({
  label,
  placeholder,
  value,
  options,
  onSelect,
  searchable = false,
  searchPlaceholder = 'Search',
  filter,
  emptyText = 'Nothing matched.',
}: {
  label?: string;
  placeholder: string;
  value: string | null;
  options: Option[];
  onSelect: (key: string) => void;
  searchable?: boolean;
  searchPlaceholder?: string;
  filter?: (options: Option[], query: string) => Option[];
  emptyText?: string;
}) {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState('');

  const selected = options.find((o) => o.key === value) ?? null;

  const shown = useMemo(() => {
    if (!searchable || !query.trim()) return options;
    if (filter) return filter(options, query);
    const text = query.trim().toLowerCase();
    return options.filter(
      (o) =>
        o.label.toLowerCase().includes(text) ||
        (o.sublabel ?? '').toLowerCase().includes(text)
    );
  }, [options, query, searchable, filter]);

  const choose = (key: string) => {
    onSelect(key);
    setOpen(false);
    setQuery('');
  };

  return (
    <View style={{ marginBottom: theme.space(5) }}>
      {label ? <Text style={styles.label}>{label}</Text> : null}

      <Pressable
        onPress={() => setOpen(true)}
        accessibilityRole="button"
        accessibilityLabel={label ?? placeholder}
        style={({ pressed }) => [styles.field, pressed && { opacity: 0.7 }]}
      >
        <View style={{ flex: 1 }}>
          <Text style={selected ? styles.valueText : styles.placeholder}>
            {selected ? selected.label : placeholder}
          </Text>
          {selected?.sublabel ? (
            <Text style={styles.valueSub}>{selected.sublabel}</Text>
          ) : null}
        </View>
        <Text style={styles.caret}>⌄</Text>
      </Pressable>

      <Modal
        visible={open}
        animationType="slide"
        transparent
        onRequestClose={() => setOpen(false)}
      >
        <Pressable style={styles.backdrop} onPress={() => setOpen(false)} />
        <View style={styles.sheet}>
          <View style={styles.grabber} />
          <View style={styles.sheetHead}>
            <Text style={styles.sheetTitle}>{label ?? placeholder}</Text>
            <Pressable
              onPress={() => setOpen(false)}
              accessibilityRole="button"
              accessibilityLabel="Close"
              hitSlop={{ top: 14, bottom: 14, left: 14, right: 14 }}
            >
              <Text style={styles.close}>Done</Text>
            </Pressable>
          </View>

          {searchable ? (
            <TextInput
              value={query}
              onChangeText={setQuery}
              placeholder={searchPlaceholder}
              placeholderTextColor="#94A3B8"
              autoCorrect={false}
              autoCapitalize="none"
              style={styles.search}
            />
          ) : null}

          <ScrollView keyboardShouldPersistTaps="handled">
            {shown.length === 0 ? (
              <Text style={styles.empty}>{emptyText}</Text>
            ) : null}

            {shown.map((option) => {
              const isSelected = option.key === value;
              return (
                <Pressable
                  key={option.key}
                  onPress={() => !option.disabled && choose(option.key)}
                  accessibilityRole="button"
                  disabled={option.disabled}
                  style={({ pressed }) => [
                    styles.row,
                    isSelected && styles.rowSelected,
                    option.disabled && { opacity: 0.45 },
                    pressed && { backgroundColor: accent.tint },
                  ]}
                >
                  <View style={{ flex: 1 }}>
                    <Text style={styles.rowLabel}>{option.label}</Text>
                    {option.sublabel ? (
                      <Text style={styles.rowSub}>{option.sublabel}</Text>
                    ) : null}
                    {option.meta ? (
                      <Text style={styles.rowMeta}>{option.meta}</Text>
                    ) : null}
                  </View>
                  {isSelected ? <Text style={styles.tick}>✓</Text> : null}
                </Pressable>
              );
            })}
            <View style={{ height: theme.space(8) }} />
          </ScrollView>
        </View>
      </Modal>
    </View>
  );
}

const styles = StyleSheet.create({
  label: {
    fontSize: theme.font.small,
    fontWeight: '700',
    color: theme.colors.text,
    marginBottom: theme.space(2),
  },
  field: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: '#FFFFFF',
    borderColor: accent.border,
    borderWidth: 1,
    borderRadius: theme.radius.lg,
    paddingHorizontal: theme.space(4),
    paddingVertical: theme.space(4),
    minHeight: 56,
  },
  placeholder: { fontSize: theme.font.body, color: '#94A3B8' },
  valueText: {
    fontSize: theme.font.body,
    fontWeight: '600',
    color: theme.colors.text,
  },
  valueSub: {
    fontSize: theme.font.tiny,
    color: theme.colors.textMuted,
    marginTop: theme.space(1),
  },
  caret: {
    fontSize: 22,
    color: theme.colors.textMuted,
    marginLeft: theme.space(3),
    marginTop: -6,
  },

  backdrop: { flex: 1, backgroundColor: 'rgba(15,23,42,0.35)' },
  sheet: {
    position: 'absolute',
    left: 0,
    right: 0,
    bottom: 0,
    maxHeight: '82%',
    backgroundColor: theme.colors.bg,
    borderTopLeftRadius: 22,
    borderTopRightRadius: 22,
    paddingHorizontal: theme.space(5),
    paddingBottom: theme.space(4),
  },
  grabber: {
    alignSelf: 'center',
    width: 44,
    height: 5,
    borderRadius: 3,
    backgroundColor: '#CBD5E1',
    marginTop: theme.space(3),
    marginBottom: theme.space(3),
  },
  sheetHead: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    marginBottom: theme.space(4),
  },
  sheetTitle: {
    fontSize: theme.font.h2,
    fontWeight: '800',
    color: theme.colors.text,
    flex: 1,
  },
  close: {
    fontSize: theme.font.body,
    fontWeight: '700',
    color: theme.colors.purple,
  },
  search: {
    backgroundColor: '#FFFFFF',
    borderColor: accent.border,
    borderWidth: 1,
    borderRadius: theme.radius.lg,
    paddingHorizontal: theme.space(4),
    paddingVertical: theme.space(3.5),
    fontSize: theme.font.body,
    color: theme.colors.text,
    marginBottom: theme.space(4),
  },
  row: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: '#FFFFFF',
    borderColor: accent.border,
    borderWidth: 1,
    borderRadius: theme.radius.lg,
    padding: theme.space(4),
    marginBottom: theme.space(3),
  },
  rowSelected: { borderColor: theme.colors.purple, borderWidth: 2 },
  rowLabel: {
    fontSize: theme.font.body,
    fontWeight: '700',
    color: theme.colors.text,
  },
  rowSub: {
    fontSize: theme.font.small,
    lineHeight: 20,
    color: theme.colors.textMuted,
    marginTop: theme.space(1),
  },
  rowMeta: {
    fontSize: theme.font.tiny,
    color: theme.colors.textMuted,
    marginTop: theme.space(2),
  },
  tick: {
    fontSize: 20,
    color: theme.colors.purple,
    marginLeft: theme.space(3),
    fontWeight: '700',
  },
  empty: {
    fontSize: theme.font.small,
    color: theme.colors.textMuted,
    textAlign: 'center',
    paddingVertical: theme.space(6),
  },
});
