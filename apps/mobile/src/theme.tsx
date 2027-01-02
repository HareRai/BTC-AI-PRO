import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from "react";
import { Appearance, useColorScheme } from "react-native";
import * as SecureStore from "expo-secure-store";
import * as SystemUI from "expo-system-ui";
import { palettes, readThemeMode, resolveTheme, type Palette, type ResolvedTheme, type ThemeMode } from "./themePreference";

const key = "btc.appearance.theme.v1";
const ThemeContext = createContext<{
  mode: ThemeMode;
  colorScheme: ResolvedTheme;
  colors: Palette;
  setMode: (mode: ThemeMode) => Promise<void>;
}>({
  mode: "system",
  colorScheme: "dark",
  colors: palettes.dark,
  setMode: async () => {},
});

export const useTheme = () => useContext(ThemeContext);

// Cache each component's styles by palette rather than generating them on quote ticks.
export function themedStyles<T>(create: (colors: Palette) => T) {
  const styles = new WeakMap<Palette, { value: T }>();
  return function useStyles() {
    const { colors } = useTheme();
    let cached = styles.get(colors);
    if (!cached) {
      cached = { value: create(colors) };
      styles.set(colors, cached);
    }
    return cached.value;
  };
}

export function AppearanceProvider({ children }: { children: ReactNode }) {
  const [mode, updateMode] = useState<ThemeMode>("system");
  const changed = useRef(false);
  const pending = useRef(Promise.resolve());
  const system = useColorScheme();
  const colorScheme = resolveTheme(mode, system);
  const colors = palettes[colorScheme];

  useEffect(() => {
    let mounted = true;
    void SecureStore.getItemAsync(key).then((stored) => {
      if (mounted && !changed.current) updateMode(readThemeMode(stored));
    }).catch(() => {});
    return () => { mounted = false; };
  }, []);

  useEffect(() => {
    // "unspecified" removes the app override so Android changes remain observable.
    Appearance.setColorScheme(mode === "system" ? "unspecified" : mode);
  }, [mode]);
  useEffect(() => {
    void SystemUI.setBackgroundColorAsync(colors.background).catch(() => {});
  }, [colors.background]);

  const setMode = useCallback((next: ThemeMode) => {
    changed.current = true;
    updateMode(next);
    const save = pending.current.then(() => SecureStore.setItemAsync(key, next));
    pending.current = save.catch(() => {});
    return save;
  }, []);

  return <ThemeContext.Provider value={{ mode, setMode, colorScheme, colors }}>{children}</ThemeContext.Provider>;
}
