import type { ReactNode } from "react";
import { App as AntApp, ConfigProvider } from "antd";

import { antdTheme } from "../theme/antdTheme";

type AppProvidersProps = {
  children: ReactNode;
};

export default function AppProviders({ children }: AppProvidersProps) {
  return (
    <ConfigProvider
      theme={antdTheme}
      componentSize="middle"
    >
      <AntApp>{children}</AntApp>
    </ConfigProvider>
  );
}
