import type { ReactNode } from "react";
import {
  AimOutlined,
  BulbOutlined,
  ClusterOutlined,
  ExperimentOutlined,
  FileTextOutlined,
  GlobalOutlined,
  LogoutOutlined,
  MessageOutlined,
  MenuFoldOutlined,
  MenuUnfoldOutlined,
  SafetyCertificateOutlined,
  SettingOutlined,
  TeamOutlined,
} from "@ant-design/icons";
import { Button, Drawer, Flex, Grid, Layout, Menu, Typography } from "antd";
import type { MenuProps } from "antd";

import type { AuthUser, PlatformName, SocialPlatform } from "../../lib/api";
import { platformLabel, type PageId } from "../../lib/app-helpers";
import TopBar from "./TopBar";

const { Content, Header, Sider } = Layout;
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
  { id: "content-management", label: "Content Management", kicker: "02", icon: <FileTextOutlined /> },
  { id: "content-enrichment", label: "Content Enrichment", kicker: "03", icon: <BulbOutlined /> },
  { id: "issue-detection", label: "Issue Detection", kicker: "04", icon: <ClusterOutlined /> },
  { id: "geo-intelligence", label: "Geo Intelligence", kicker: "05", icon: <GlobalOutlined /> },
  { id: "comment-enrichment", label: "Comment Enrichment", kicker: "06", icon: <MessageOutlined /> },
  { id: "admin-settings", label: "Admin Settings", kicker: "07", icon: <SettingOutlined /> },
  { id: "user-management", label: "User Management", kicker: "08", icon: <TeamOutlined /> },
  { id: "instagram-auth", label: "Auth", kicker: "09", icon: <LogoutOutlined /> },
  { id: "instagram-lab", label: "Lab", kicker: "10", icon: <ExperimentOutlined /> },
  { id: "instagram-targets", label: "Targets", kicker: "11", icon: <AimOutlined /> },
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
  const platformNameLabel = platformLabel(activePlatform, platforms);
  const isDesktop = Boolean(screens.lg);
  const isCompactSidebar = isDesktop && isSidebarCollapsed;

  const menuItems: MenuProps["items"] = NAV_ITEMS.map((item) => {
    const navLabel =
      item.id === "user-management" ||
      item.id === "running-jobs" ||
      item.id === "content-management" ||
      item.id === "content-enrichment" ||
      item.id === "comment-enrichment" ||
      item.id === "issue-detection" ||
      item.id === "geo-intelligence" ||
      item.id === "admin-settings"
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

      <Layout className="app-shell-main">
        <Header className="app-shell-header">
          <TopBar
            activePage={activePage}
            activePlatform={activePlatform}
            currentUser={currentUser}
            healthEnvironment={healthEnvironment}
            healthStatus={healthStatus}
            onLogout={onLogout}
            onRefreshData={onRefreshData}
            onSetActivePlatform={onSetActivePlatform}
            onToggleSidebar={onToggleSidebar}
            platforms={platforms}
          />
        </Header>

        <Content className="app-shell-content">
          <div className="page-body-shell">{children}</div>
        </Content>
      </Layout>
    </Layout>
  );
}
