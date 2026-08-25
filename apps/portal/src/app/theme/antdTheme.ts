import { type ThemeConfig } from "antd";

export const portalTheme: ThemeConfig = {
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
