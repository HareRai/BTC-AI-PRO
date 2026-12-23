export type ThemeMode = "system" | "light" | "dark";
export type ResolvedTheme = Exclude<ThemeMode, "system">;

export const themeOptions = [
  ["system", "跟随系统"],
  ["light", "浅色"],
  ["dark", "深色"],
] as const;

export function readThemeMode(stored: unknown): ThemeMode {
  return stored === "light" || stored === "dark" ? stored : "system";
}

export function resolveTheme(mode: ThemeMode, system: unknown): ResolvedTheme {
  return mode === "system" ? (system === "light" ? "light" : "dark") : mode;
}

export const palettes = {
  dark: {
    background: "#0A111C", surface: "#111F30", navigation: "#101C2B",
    input: "#091424", control: "#172E44", selected: "#17473F",
    border: "#263950", text: "#F1F6FC", body: "#E2EAF6", muted: "#A7B7CA",
    accent: "#75E9CB", danger: "#FF94A1", warning: "#FFBA72",
    chartGrid: "#243750", bitcoin: "#FFB661", onBitcoin: "#2A1801",
  },
  light: {
    background: "#F1F5F9", surface: "#FFFFFF", navigation: "#FFFFFF",
    input: "#F3F7FB", control: "#E3EBF4", selected: "#D5F2E8",
    border: "#B7C7D7", text: "#112338", body: "#263A51", muted: "#465E75",
    accent: "#00644E", danger: "#AD2340", warning: "#885001",
    chartGrid: "#D0DCEA", bitcoin: "#FFBF6A", onBitcoin: "#342000",
  },
} satisfies Record<ResolvedTheme, Record<string, string>>;

export type Palette = { [K in keyof typeof palettes.dark]: string };
