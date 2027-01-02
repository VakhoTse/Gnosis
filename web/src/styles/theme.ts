export const THEMES = [
  'dark',
  'light',
  'midnight',
  'nord',
  'forest',
  'sunset',
  'rose',
  'violet',
  'ocean',
  'mono',
] as const;

export type Theme = (typeof THEMES)[number];

export const DEFAULT_THEME: Theme = 'dark';
export const THEME_STORAGE_KEY = 'gnosis.theme';

export const THEME_META: Record<Theme, { label: string; swatch: string }> = {
  dark: { label: 'Dark', swatch: '#7c9cff' },
  light: { label: 'Light', swatch: '#3b5bdb' },
  midnight: { label: 'Midnight', swatch: '#6ea8ff' },
  nord: { label: 'Nord', swatch: '#88c0d0' },
  forest: { label: 'Forest', swatch: '#6fcf97' },
  sunset: { label: 'Sunset', swatch: '#ff8a5b' },
  rose: { label: 'Rose', swatch: '#f472b6' },
  violet: { label: 'Violet', swatch: '#a78bfa' },
  ocean: { label: 'Ocean', swatch: '#38bdf8' },
  mono: { label: 'Mono', swatch: '#ffffff' },
};

export function isTheme(value: unknown): value is Theme {
  return typeof value === 'string' && (THEMES as readonly string[]).includes(value);
}
