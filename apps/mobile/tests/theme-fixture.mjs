import { palettes } from "../src/themePreference.ts";

export function makeThemeFixture(theme = "dark", mode = "system") {
  const colors = palettes[theme];
  return {
    useTheme: () => ({ colors, mode, colorScheme: theme, setMode: async () => {} }),
    themedStyles: (create) => () => create(colors),
  };
}
