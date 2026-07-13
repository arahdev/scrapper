import type { ReactNode } from "react";
import {
  AimOutlined,
  ExperimentOutlined,
  LogoutOutlined,
  MenuFoldOutlined,
  MenuUnfoldOutlined,
  MoonOutlined,
  ReloadOutlined,
  SafetyCertificateOutlined,
  SunOutlined,
  TeamOutlined,
} from "@ant-design/icons";
import { Button, Drawer, Flex, Grid, Layout, Menu, Select, Space, Tag, Tooltip, Typography } from "antd";
import type { MenuProps } from "antd";

import type { AuthUser, PlatformName, SocialPlatform } from "../../lib/api";
import { pageTitle, platformLabel, type PageId } from "../../lib/app-helpers";
import { useThemeMode } from "../providers/ThemeModeProvider";

const { Content, Sider } = Layout;
const { Text, Title, Paragraph } = Typography;
const { useBreakpoint } = Grid;

type OperationalShellProps = {
  activePage: PageId;
  activePlatform: PlatformName;
  currentUser: AuthUser;
  children: ReactNode;
  healthEnvironment: string | null;
  healthStatus: string | null;
  isSidebarCollapsed: boolean;
  onLogout: () => void;
  onRefreshData: () => Promise<void>;
  onSetActivePage: (page: PageId) => void;
  onSetActivePlatform: (platform: PlatformName) => void;
  onToggleSidebar: () => void;
  platforms: SocialPlatform[];
};

const NAV_ITEMS: Array<{ id: PageId; label: string; kicker: string; icon: ReactNode }> = [
  { id: "running-jobs", label: "Running Jobs", kicker: "01", icon: <SafetyCertificateOutlined /> },
  { id: "user-management", label: "User Management", kicker: "02", icon: <TeamOutlined /> },
  { id: "instagram-auth", label: "Auth", kicker: "03", icon: <LogoutOutlined /> },
  { id: "instagram-lab", label: "Lab", kicker: "04", icon: <ExperimentOutlined /> },
  { id: "instagram-targets", label: "Targets", kicker: "05", icon: <AimOutlined /> },
];

export default function OperationalShell({
  activePage,
  activePlatform,
  children,
  currentUser,
  healthEnvironment,
  healthStatus,
  isSidebarCollapsed,
  onLogout,
  onRefreshData,
  onSetActivePage,
  onSetActivePlatform,
  onToggleSidebar,
  platforms,
}: OperationalShellProps) {
  const screens = useBreakpoint();
  const { mode, toggleMode } = useThemeMode();
  const platformNameLabel = platformLabel(activePlatform, platforms);
  const isDesktop = Boolean(screens.lg);
  const isCompactSidebar = isDesktop && isSidebarCollapsed;

  const menuItems: MenuProps["items"] = NAV_ITEMS.map((item) => {
    const navLabel =
      item.id === "user-management" || item.id === "running-jobs"
        ? item.label
        : `${platformNameLabel} ${item.label}`;

    return {
      key: item.id,
      icon: item.icon,
      label: (
        <Flex align="center" justify="space-between" gap={12}>
          <span>{navLabel}</span>
          {!isSidebarCollapsed ? <Text className="nav-kicker-text">{item.kicker}</Text> : null}
        </Flex>
      ),
      title: navLabel,
    };
  });

  const shellSidebar = (
    <Flex vertical className="sidebar-pane">
      <Flex align="start" justify="space-between" gap={16} className="sidebar-section">
        <div className={isCompactSidebar ? "sidebar-brand-compact" : undefined}>
          <div className={`sidebar-brand-content ${isCompactSidebar ? "is-collapsed" : ""}`}>
            <Text className="eyebrow-text inverse">Analytics Console</Text>
            <Title level={3} className="sidebar-title">
              Operations
            </Title>
            <Paragraph className="sidebar-copy">
              Dashboard operasional untuk orchestrasi scraping, monitoring worker, dan lab eksplorasi extractor.
            </Paragraph>
          </div>
        </div>
        {isDesktop ? (
          <Button
            type="text"
            shape="circle"
            icon={isSidebarCollapsed ? <MenuUnfoldOutlined /> : <MenuFoldOutlined />}
            className="sidebar-toggle-button"
            onClick={onToggleSidebar}
            aria-label={isSidebarCollapsed ? "Expand left sidebar" : "Collapse left sidebar"}
          />
        ) : null}
      </Flex>

      <Menu
        mode="inline"
        selectedKeys={[activePage]}
        items={menuItems}
        inlineCollapsed={isDesktop ? isSidebarCollapsed : false}
        onClick={({ key }) => {
          onSetActivePage(key as PageId);
          if (!isDesktop && isSidebarCollapsed) {
            onToggleSidebar();
          }
        }}
        className="sidebar-menu"
      />

      <div className={`sidebar-status-card ${isCompactSidebar ? "is-collapsed" : ""}`}>
        <div className="sidebar-status-card-content">
          <Text className="eyebrow-text inverse-muted">API</Text>
          <Title level={4} className="sidebar-status-title">
            {healthStatus === "ok" ? "Healthy" : "Unknown"}
          </Title>
          <Paragraph className="sidebar-copy compact">
            Environment: {healthEnvironment || "loading"}
          </Paragraph>
          <div className="sidebar-divider" />
          <Text className="eyebrow-text inverse-muted">Signed In</Text>
          <Paragraph className="sidebar-user-name">
            {currentUser.display_name || currentUser.email}
          </Paragraph>
          <Paragraph className="sidebar-copy compact">{currentUser.role}</Paragraph>
          <Button block icon={<LogoutOutlined />} onClick={onLogout}>
            Logout
          </Button>
        </div>
      </div>
      {isCompactSidebar ? (
        <Button
          type="text"
          shape="circle"
          icon={<LogoutOutlined />}
          className="sidebar-logout-compact"
          onClick={onLogout}
          aria-label="Logout"
        />
      ) : null}
    </Flex>
  );

  return (
    <Layout className="app-shell-layout">
      {isDesktop ? (
        <Sider
          width={288}
          collapsedWidth={96}
          collapsed={isSidebarCollapsed}
          className={`app-shell-sider ${isCompactSidebar ? "app-shell-sider-collapsed" : ""}`}
        >
          {shellSidebar}
        </Sider>
      ) : (
        <Drawer
          open={isSidebarCollapsed}
          placement="left"
          closable={false}
          width={320}
          styles={{ body: { padding: 0 } }}
          onClose={onToggleSidebar}
        >
          {shellSidebar}
        </Drawer>
      )}

      <Layout>
        <Content className="app-shell-content">
          <Flex justify="space-between" align={isDesktop ? "start" : "stretch"} gap={16} wrap className="page-header">
            <div>
              <Text className="eyebrow-text">Analytics Dashboard</Text>
              <Title level={2} className="page-title">
                {pageTitle(activePage, activePlatform, platforms)}
              </Title>
            </div>

            <Space wrap size="middle" className="header-actions">
              {!isDesktop ? (
                <Button icon={<MenuUnfoldOutlined />} onClick={onToggleSidebar}>
                  Menu
                </Button>
              ) : null}
              {activePage !== "user-management" ? (
                <Select
                  className="platform-switcher"
                  value={activePlatform}
                  onChange={(value) => onSetActivePlatform(value as PlatformName)}
                  options={platforms.map((platform) => ({
                    value: platform.name,
                    label: platform.display_name,
                  }))}
                />
              ) : null}
              <Tag color={healthStatus === "ok" ? "success" : "default"}>
                API: {healthStatus || "loading"}
              </Tag>
              <Tooltip title={mode === "light" ? "Aktifkan dark mode" : "Aktifkan light mode"}>
                <Button
                  shape="circle"
                  icon={mode === "light" ? <MoonOutlined /> : <SunOutlined />}
                  onClick={toggleMode}
                  aria-label={mode === "light" ? "Aktifkan dark mode" : "Aktifkan light mode"}
                />
              </Tooltip>
              {activePage !== "instagram-lab" ? (
                <Tooltip title="Refresh Data">
                  <Button shape="circle" icon={<ReloadOutlined />} onClick={() => void onRefreshData()} aria-label="Refresh Data" />
                </Tooltip>
              ) : null}
            </Space>
          </Flex>

          {children}
        </Content>
      </Layout>
    </Layout>
  );
}
