import { Injectable, effect, signal } from '@angular/core';
import {
  DEFAULT_THEME,
  THEMES,
  THEME_STORAGE_KEY,
  Theme,
  isTheme,
} from '../../styles/theme';

function readStoredTheme(): Theme | null {
  try {
    const value = localStorage.getItem(THEME_STORAGE_KEY);
    return isTheme(value) ? value : null;
  } catch {
    return null;
  }
}

function resolveInitialTheme(): Theme {
  const stored = readStoredTheme();
  if (stored) return stored;
  if (typeof window === 'undefined' || typeof window.matchMedia !== 'function') {
    return DEFAULT_THEME;
  }
  return window.matchMedia('(prefers-color-scheme: light)').matches ? 'light' : DEFAULT_THEME;
}

@Injectable({ providedIn: 'root' })
export class ThemeService {
  readonly themes = THEMES;
  readonly theme = signal<Theme>(resolveInitialTheme());

  constructor() {
    effect(() => {
      const theme = this.theme();
      document.documentElement.setAttribute('data-theme', theme);
      try {
        localStorage.setItem(THEME_STORAGE_KEY, theme);
      } catch {
      }
    });
  }

  setTheme(theme: Theme): void {
    this.theme.set(theme);
  }

  cycle(): void {
    const index = THEMES.indexOf(this.theme());
    this.theme.set(THEMES[(index + 1) % THEMES.length]);
  }
}
