import { MonitorProvider } from "../src/Monitor";
import { Tabs } from "expo-router";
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
    <Provider>
      <PlanProvider>
        <MonitorProvider>
          <StatusBar style="light" />
          <Tabs
            screenOptions={{
              headerShown: false,
              tabBarLabelPosition: "below-icon",
              tabBarStyle: {
                backgroundColor: "#101C2B",
                borderTopColor: "#243043",
              },
              tabBarActiveTintColor: "#75E9CB",
              tabBarInactiveTintColor: "#A0AFC2",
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
                      color={typeof color === "string" ? color : "#A0AFC2"}
                    />
                  ),
                }}
              />
            ))}
          </Tabs>
        </MonitorProvider>
      </PlanProvider>
    </Provider>
  );
}
