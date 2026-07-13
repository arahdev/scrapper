import type { ThemeConfig } from "antd";

export const antdTheme: ThemeConfig = {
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
    Select: {
      controlHeight: 44,
    },
    Drawer: {
      colorBgElevated: "#ffffff",
    },
    Tag: {
      borderRadiusSM: 999,
    },
  },
};
