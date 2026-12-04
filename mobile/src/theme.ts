// Vitalue design tokens — taken from the logo.
export const theme = {
  colors: {
    purple: '#6366F1',
    purpleDark: '#4F46E5',
    teal: '#14B8A6',
    navy: '#0B1120',
    navySoft: '#131B2E',
    surface: '#FFFFFF',
    bg: '#F6F8FB',
    border: '#E2E8F0',
    text: '#0F172A',
    textMuted: '#64748B',
    textOnDark: '#E2E8F0',
    textOnDarkMuted: '#94A3B8',
    danger: '#DC2626',
    success: '#059669',
  },
  radius: { sm: 8, md: 12, lg: 16, pill: 999 },
  space: (n: number) => n * 4,
  font: {
    h1: 32,
    h2: 22,
    body: 16,
    small: 14,
    tiny: 12,
  },
} as const;

export type Theme = typeof theme;
