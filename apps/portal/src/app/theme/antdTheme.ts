import { theme, type ThemeConfig } from "antd";

export type AppThemeMode = "light" | "dark";

const lightTheme: ThemeConfig = {
  token: {
    colorPrimary: "#3157d5",
    colorSuccess: "#14b86a",
    colorWarning: "#dd9a26",
    colorError: "#e25555",
    colorInfo: "#3157d5",
    colorBgLayout: "#f6f8fc",
    colorBgContainer: "#ffffff",
    colorBorder: "#e5e9f2",
    colorBorderSecondary: "#eef2f8",
    colorText: "#141927",
    colorTextSecondary: "#6d768c",
    colorTextTertiary: "#9aa3b5",
    colorLink: "#3157d5",
    borderRadius: 10,
    borderRadiusLG: 14,
    boxShadow: "0 10px 30px rgba(25, 34, 57, 0.07)",
    boxShadowSecondary: "0 6px 18px rgba(25, 34, 57, 0.05)",
    fontFamily: '"Inter", "Plus Jakarta Sans", "Segoe UI", sans-serif',
  },
  components: {
    Button: {
      borderRadius: 10,
      controlHeight: 38,
      fontWeight: 700,
    },
    Card: {
      borderRadiusLG: 14,
      headerFontSize: 15,
    },
    Drawer: {
      colorBgElevated: "#ffffff",
    },
    Input: {
      borderRadius: 10,
      controlHeight: 38,
    },
    Select: {
      borderRadius: 10,
      controlHeight: 38,
    },
    Table: {
      borderColor: "#eef2f8",
      headerBg: "#f8faff",
      headerColor: "#6d768c",
      rowHoverBg: "#f7f9ff",
    },
    Menu: {
      itemBorderRadius: 10,
      itemColor: "#2a3348",
      itemHoverColor: "#3157d5",
      itemSelectedBg: "#eef3ff",
      itemSelectedColor: "#3157d5",
    },
    Segmented: {
      itemSelectedBg: "#ffffff",
      itemSelectedColor: "#3157d5",
    },
    Tag: {
      borderRadiusSM: 999,
    },
  },
};

const darkTheme: ThemeConfig = {
  algorithm: theme.darkAlgorithm,
  token: {
    colorPrimary: "#86a0ff",
    colorSuccess: "#32d583",
    colorWarning: "#fdb022",
    colorError: "#f97066",
    colorInfo: "#86a0ff",
    colorBgLayout: "#0f172a",
    colorBgContainer: "#121d35",
    colorBorder: "#263553",
    colorBorderSecondary: "#1f2b44",
    colorText: "#e7edff",
    colorTextSecondary: "#aab7d8",
    colorTextTertiary: "#7f8db1",
    colorLink: "#9db1ff",
    borderRadius: 10,
    borderRadiusLG: 14,
    boxShadow: "0 18px 44px rgba(2, 6, 23, 0.34)",
    boxShadowSecondary: "0 14px 32px rgba(2, 6, 23, 0.24)",
    fontFamily: '"Inter", "Plus Jakarta Sans", "Segoe UI", sans-serif',
  },
  components: {
    Button: {
      borderRadius: 10,
      controlHeight: 38,
      fontWeight: 700,
    },
    Card: {
      borderRadiusLG: 14,
      headerFontSize: 15,
    },
    Drawer: {
      colorBgElevated: "#121d35",
    },
    Input: {
      borderRadius: 10,
      controlHeight: 38,
    },
    Select: {
      borderRadius: 10,
      controlHeight: 38,
    },
    Table: {
      borderColor: "#1f2b44",
      headerBg: "#16233f",
      headerColor: "#aab7d8",
      rowHoverBg: "#182642",
    },
    Menu: {
      itemBorderRadius: 10,
      itemColor: "#c4cff0",
      itemHoverColor: "#ffffff",
      itemSelectedBg: "rgba(134, 160, 255, 0.18)",
      itemSelectedColor: "#ffffff",
    },
    Segmented: {
      itemSelectedBg: "#1b2947",
      itemSelectedColor: "#ffffff",
    },
    Tag: {
      borderRadiusSM: 999,
    },
  },
};

export function getPortalTheme(mode: AppThemeMode): ThemeConfig {
  return mode === "dark" ? darkTheme : lightTheme;
}
