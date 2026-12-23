import { AppearanceProvider, useTheme } from "../src/theme";
import { MonitorProvider } from "../src/Monitor";
import { DarkTheme, DefaultTheme, Tabs, ThemeProvider } from "expo-router";
import Feather from "@expo/vector-icons/Feather";
import { StatusBar } from "expo-status-bar";
import { Provider } from "../src/feed";

import { PlanProvider } from "../src/plans";

const tabs = [
  ["index", "首页", "home"],
  ["market", "行情", "activity"],
  ["analysis", "分析", "bar-chart-2"],
  ["strategy", "策略", "layers"],
  ["backtest", "回测", "clock"],
  ["settings", "设置", "settings"],
] as const;
export default function Root() {
  return (
    <AppearanceProvider>
      <Navigation />
    </AppearanceProvider>
  );
}

function Navigation() {
  const { colorScheme, colors } = useTheme();
  const base = colorScheme === "dark" ? DarkTheme : DefaultTheme;
  return (
    <ThemeProvider
      value={{
        ...base,
        colors: {
          ...base.colors,
          background: colors.background,
          card: colors.navigation,
          border: colors.border,
          text: colors.text,
          primary: colors.accent,
          notification: colors.danger,
        },
      }}
    >
      <Provider>
        <PlanProvider>
          <MonitorProvider>
            <StatusBar style={colorScheme === "dark" ? "light" : "dark"} />
            <Tabs
              screenOptions={{
                headerShown: false,
                sceneStyle: { backgroundColor: colors.background },
                tabBarLabelPosition: "below-icon",
                tabBarStyle: {
                  backgroundColor: colors.navigation,
                  borderTopColor: colors.border,
                },
                tabBarActiveTintColor: colors.accent,
                tabBarInactiveTintColor: colors.muted,
                tabBarLabelStyle: { fontSize: 12 },
                tabBarAllowFontScaling: false,
              }}
            >
              {tabs.map(([name, title, icon]) => (
                <Tabs.Screen
                  key={name}
                  name={name}
                  options={{
                    title,
                    tabBarIcon: ({ color }) => (
                      <Feather
                        name={icon}
                        size={20}
                        color={typeof color === "string" ? color : colors.muted}
                      />
                    ),
                  }}
                />
              ))}
            </Tabs>
          </MonitorProvider>
        </PlanProvider>
      </Provider>
    </ThemeProvider>
  );
}
