import type { ReactNode } from "react";
import { App as AntApp, ConfigProvider } from "antd";

import ThemeModeProvider, { useThemeMode } from "./ThemeModeProvider";
import { getPortalTheme } from "../theme/antdTheme";

type AppProvidersProps = {
  children: ReactNode;
};

export default function AppProviders({ children }: AppProvidersProps) {
  return (
    <ThemeModeProvider>
      <ConfiguredAppProviders>{children}</ConfiguredAppProviders>
    </ThemeModeProvider>
  );
}

function ConfiguredAppProviders({ children }: AppProvidersProps) {
  const { mode } = useThemeMode();

  return (
    <ConfigProvider theme={getPortalTheme(mode)} componentSize="middle">
      <AntApp>{children}</AntApp>
    </ConfigProvider>
  );
}
