import { theme, type ThemeConfig } from "antd";

export type AppThemeMode = "light" | "dark";

const lightTheme: ThemeConfig = {
  token: {
    colorPrimary: "#3d5afe",
    colorSuccess: "#12b76a",
    colorWarning: "#f59e0b",
    colorError: "#ef4444",
    colorInfo: "#3d5afe",
    colorBgLayout: "#f4f7fe",
    colorBgContainer: "#ffffff",
    colorBorder: "#e6ecfb",
    colorBorderSecondary: "#edf2ff",
    colorText: "#1b2559",
    colorTextSecondary: "#7f89b0",
    colorTextTertiary: "#a3aed0",
    colorLink: "#3d5afe",
    borderRadius: 20,
    borderRadiusLG: 28,
    boxShadow: "0 12px 40px rgba(11, 20, 55, 0.08)",
    boxShadowSecondary: "0 12px 32px rgba(11, 20, 55, 0.06)",
    fontFamily: '"Plus Jakarta Sans", "Inter", "Segoe UI", sans-serif',
  },
  components: {
    Layout: {
      siderBg: "#ffffff",
      headerBg: "transparent",
      bodyBg: "transparent",
      triggerBg: "transparent",
    },
    Card: {
      borderRadiusLG: 28,
      headerFontSize: 18,
    },
    Button: {
      borderRadius: 999,
      controlHeight: 44,
      fontWeight: 600,
    },
    Input: {
      controlHeight: 44,
    },
    Select: {
      controlHeight: 44,
    },
    Table: {
      borderColor: "#edf2ff",
      headerBg: "#f8faff",
      headerColor: "#7f89b0",
      rowHoverBg: "#f7f9ff",
    },
    Menu: {
      itemBg: "transparent",
      itemColor: "#7f89b0",
      itemHoverColor: "#1b2559",
      itemSelectedColor: "#3d5afe",
      itemSelectedBg: "#eef3ff",
      itemActiveBg: "#f5f8ff",
      iconSize: 16,
    },
    Drawer: {
      colorBgElevated: "#ffffff",
    },
    Tag: {
      borderRadiusSM: 999,
    },
  },
};

const darkTheme: ThemeConfig = {
  algorithm: theme.darkAlgorithm,
  token: {
    colorPrimary: "#7c93ff",
    colorSuccess: "#32d583",
    colorWarning: "#fdb022",
    colorError: "#f97066",
    colorInfo: "#7c93ff",
    colorBgLayout: "#0f172a",
    colorBgContainer: "#111c36",
    colorBorder: "#24314f",
    colorBorderSecondary: "#1d2942",
    colorText: "#e5ecff",
    colorTextSecondary: "#aab7d8",
    colorTextTertiary: "#7f8db1",
    colorLink: "#91a7ff",
    borderRadius: 20,
    borderRadiusLG: 28,
    boxShadow: "0 18px 48px rgba(2, 6, 23, 0.36)",
    boxShadowSecondary: "0 16px 36px rgba(2, 6, 23, 0.28)",
    fontFamily: '"Plus Jakarta Sans", "Inter", "Segoe UI", sans-serif',
  },
  components: {
    Layout: {
      siderBg: "#101a31",
      headerBg: "transparent",
      bodyBg: "transparent",
      triggerBg: "transparent",
    },
    Card: {
      borderRadiusLG: 28,
      headerFontSize: 18,
    },
    Button: {
      borderRadius: 999,
      controlHeight: 44,
      fontWeight: 600,
    },
    Input: {
      controlHeight: 44,
      activeBorderColor: "#7c93ff",
      hoverBorderColor: "#5e77ff",
    },
    Select: {
      controlHeight: 44,
    },
    Table: {
      borderColor: "#22304d",
      headerBg: "#16233f",
      headerColor: "#9fb0d8",
      rowHoverBg: "#16233f",
    },
    Menu: {
      itemBg: "transparent",
      itemColor: "#aab7d8",
      itemHoverColor: "#ffffff",
      itemSelectedColor: "#ffffff",
      itemSelectedBg: "rgba(124, 147, 255, 0.18)",
      itemActiveBg: "rgba(124, 147, 255, 0.12)",
      iconSize: 16,
    },
    Drawer: {
      colorBgElevated: "#101a31",
    },
    Tag: {
      borderRadiusSM: 999,
    },
  },
};

export function getAntdTheme(mode: AppThemeMode): ThemeConfig {
  return mode === "dark" ? darkTheme : lightTheme;
}
