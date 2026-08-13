import { type ThemeConfig } from "antd";

export const portalTheme: ThemeConfig = {
  token: {
    colorPrimary: "#245cff",
    colorSuccess: "#14b86a",
    colorWarning: "#f59e0b",
    colorError: "#ef4444",
    colorInfo: "#245cff",
    colorBgLayout: "#fbfcff",
    colorBgContainer: "#ffffff",
    colorBorder: "#dfe7f6",
    colorBorderSecondary: "#edf2fb",
    colorText: "#111832",
    colorTextSecondary: "#65708c",
    colorTextTertiary: "#98a3bd",
    colorLink: "#245cff",
    borderRadius: 8,
    borderRadiusLG: 8,
    boxShadow: "0 10px 30px rgba(26, 43, 84, 0.08)",
    boxShadowSecondary: "0 8px 22px rgba(26, 43, 84, 0.06)",
    fontFamily: '"Inter", "Plus Jakarta Sans", "Segoe UI", sans-serif',
  },
  components: {
    Button: {
      borderRadius: 8,
      controlHeight: 40,
      fontWeight: 700,
    },
    Card: {
      borderRadiusLG: 8,
      headerFontSize: 15,
    },
    Input: {
      borderRadius: 8,
      controlHeight: 40,
    },
    Select: {
      borderRadius: 8,
      controlHeight: 40,
    },
    Table: {
      borderColor: "#edf2fb",
      headerBg: "#fbfcff",
      headerColor: "#65708c",
      rowHoverBg: "#f7faff",
    },
    Menu: {
      itemBorderRadius: 8,
      itemColor: "#263453",
      itemHoverColor: "#245cff",
      itemSelectedBg: "#eef3ff",
      itemSelectedColor: "#245cff",
    },
  },
};
