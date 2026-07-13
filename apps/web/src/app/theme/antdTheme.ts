import type { ThemeConfig } from "antd";

export const antdTheme: ThemeConfig = {
  token: {
    colorPrimary: "#1d6b4f",
    colorSuccess: "#2b8a5d",
    colorWarning: "#b56b2a",
    colorError: "#b0412c",
    colorInfo: "#2d5f7d",
    colorBgLayout: "#edf2ea",
    colorBgContainer: "rgba(255, 255, 252, 0.86)",
    colorBorderSecondary: "#d5dccd",
    colorText: "#172019",
    colorTextSecondary: "#617063",
    colorLink: "#1d6b4f",
    borderRadius: 18,
    borderRadiusLG: 24,
    boxShadowSecondary: "0 18px 48px rgba(25, 44, 32, 0.08)",
    fontFamily: '"IBM Plex Sans", "Segoe UI", sans-serif',
  },
  components: {
    Layout: {
      siderBg: "linear-gradient(180deg, rgba(18, 44, 34, 0.97) 0%, rgba(19, 57, 43, 0.96) 100%)",
      headerBg: "transparent",
      bodyBg: "transparent",
      triggerBg: "transparent",
    },
    Card: {
      borderRadiusLG: 24,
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
      borderColor: "#d5dccd",
      headerBg: "#f4f7f0",
      rowHoverBg: "rgba(216, 236, 227, 0.34)",
    },
  },
};
