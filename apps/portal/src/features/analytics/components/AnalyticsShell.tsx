import { useState, type ReactNode } from "react";
import { Avatar, Button, Card, Descriptions, Flex, Input, Layout, Menu, Modal, Typography } from "antd";
import {
  BankOutlined,
  DatabaseOutlined,
  EnvironmentOutlined,
  HomeOutlined,
  LogoutOutlined,
  NumberOutlined,
  ReloadOutlined,
  SearchOutlined,
  SettingOutlined,
  UsergroupAddOutlined,
} from "@ant-design/icons";

import type { PortalUser } from "@/lib/api/types";

type Navigate = (path: string, options?: { replace?: boolean }) => void;

const navItems = [
  ["/analytics", "Overview", <HomeOutlined />],
  ["/analytics/topics", "Topics", <NumberOutlined />],
  ["/analytics/entities", "Entities", <UsergroupAddOutlined />],
  ["/analytics/locations", "Locations", <EnvironmentOutlined />],
  ["/analytics/sources", "Sources", <DatabaseOutlined />],
  ["/analytics/reports", "Reports", <BankOutlined />],
] as const;

export function getAnalyticsPageTitle(activePath: string) {
  const pageTitle = navItems.find(([path]) => path === activePath)?.[1] ?? "Overview";
  return pageTitle === "Overview" ? "Analytics Overview" : pageTitle;
}

export function AnalyticsShell({
  activePath,
  children,
  currentUser,
  logoutLoading,
  navigate,
  onLogout,
  onSearchChange,
  pageTitle,
  search,
}: {
  activePath: string;
  children: ReactNode;
  currentUser: PortalUser;
  logoutLoading: boolean;
  navigate: Navigate;
  onLogout: () => void;
  onSearchChange: (value: string) => void;
  pageTitle: string;
  search: string;
}) {
  const [settingsOpen, setSettingsOpen] = useState(false);

  return (
    <Layout className="analytics-app">
      <Layout.Sider className="analytics-sidebar" width={244} breakpoint="lg" collapsedWidth={0}>
        <button className="brand-button" onClick={() => navigate("/")}>
          <span className="brand-mark">m</span>
          <span>Social Intelligence</span>
        </button>

        <Menu
          className="portal-menu"
          mode="inline"
          selectedKeys={[activePath]}
          onClick={({ key }) => navigate(String(key))}
          items={navItems.map(([key, label, icon]) => ({ key, icon, label }))}
        />

        <div className="sidebar-spacer" />

        <Card className="profile-panel" size="small">
          <Avatar src={currentUser.picture_url} size={42}>
            {(currentUser.name || currentUser.email).slice(0, 1).toUpperCase()}
          </Avatar>
          <div>
            <strong>{currentUser.name || currentUser.display_name || currentUser.email}</strong>
            <span>{currentUser.role}</span>
          </div>
        </Card>
        <button className="sidebar-action" onClick={() => setSettingsOpen(true)}>
          <SettingOutlined />
          <span>Pengaturan</span>
        </button>
        <button className="sidebar-action danger" onClick={onLogout} disabled={logoutLoading}>
          <LogoutOutlined />
          <span>Keluar</span>
        </button>
      </Layout.Sider>

      <Layout.Content className="analytics-content">
        <Flex className="analytics-header" gap={16} align="center" wrap>
          <Typography.Title level={1}>{pageTitle}</Typography.Title>
          <Input
            className="analytics-search"
            prefix={<SearchOutlined />}
            placeholder="Cari caption, entity, event, lokasi..."
            value={search}
            onChange={(event) => onSearchChange(event.target.value)}
            onPressEnter={(event) => onSearchChange(event.currentTarget.value)}
          />
          <span className="updated-label">
            <ReloadOutlined /> Diperbarui berkala
          </span>
          <Avatar src={currentUser.picture_url} />
        </Flex>

        {children}
      </Layout.Content>

      <Modal
        title="Pengaturan Portal"
        open={settingsOpen}
        onCancel={() => setSettingsOpen(false)}
        footer={
          <Button type="primary" onClick={() => setSettingsOpen(false)}>
            Tutup
          </Button>
        }
      >
        <Descriptions column={1} size="small" bordered>
          <Descriptions.Item label="User">{currentUser.name || currentUser.display_name || currentUser.email}</Descriptions.Item>
          <Descriptions.Item label="Email">{currentUser.email}</Descriptions.Item>
          <Descriptions.Item label="Role">{currentUser.role}</Descriptions.Item>
          <Descriptions.Item label="Status">{currentUser.status}</Descriptions.Item>
        </Descriptions>
      </Modal>
    </Layout>
  );
}
