import { useState, type ReactNode } from "react";
import { Avatar, Button, Descriptions, Drawer, Dropdown, Flex, Input, Layout, Modal, Typography } from "antd";
import {
  EnvironmentOutlined,
  HomeOutlined,
  LogoutOutlined,
  MenuOutlined,
  ReloadOutlined,
  SearchOutlined,
  SettingOutlined,
  UnorderedListOutlined,
} from "@ant-design/icons";

import SocialIntelligenceIcon from "@/app/SocialIntelligenceIcon";
import type { PortalUser } from "@/lib/api/types";

import { pathFromSection, sectionFromPath, type PortalSection } from "../portalModel";

type Navigate = (path: string, options?: { replace?: boolean }) => void;

const navItems = [
  ["/analytics", "Overview", <HomeOutlined />],
  ["/analytics/issues", "Issues", <UnorderedListOutlined />],
  ["/analytics/geographic", "Geographic", <EnvironmentOutlined />],
] as const;

export function getAnalyticsPageTitle(activePath: string) {
  const pageTitle = navItems.find(([path]) => path === activePath)?.[1] ?? "Overview";
  return pageTitle === "Overview" ? "Apa yang sedang terjadi?" : pageTitle;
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
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const activeSection = sectionFromPath(activePath);
  const displayName = currentUser.name || currentUser.display_name || currentUser.email;

  const goToSection = (section: PortalSection) => navigate(pathFromSection(section));
  const openSettings = () => {
    setMobileMenuOpen(false);
    setSettingsOpen(true);
  };
  const logoutFromMobileMenu = () => {
    setMobileMenuOpen(false);
    onLogout();
  };
  const navigateHomeFromMobileMenu = () => {
    setMobileMenuOpen(false);
    navigate("/");
  };
  const navigateLandingSectionFromMobileMenu = (hash: string) => {
    setMobileMenuOpen(false);
    navigate(`/${hash}`);
    window.setTimeout(() => document.querySelector(hash)?.scrollIntoView({ block: "start" }), 80);
  };

  return (
    <Layout className="si-app">
      <Layout.Header className="si-topbar">
        <Flex className="si-topbar-inner" align="center" justify="space-between" gap={18}>
          <button className="brand-button si-brand-button" onClick={() => navigate("/")}>
            <span className="brand-mark">
              <SocialIntelligenceIcon aria-hidden="true" focusable="false" />
            </span>
            <span>Social Intelligence</span>
          </button>

          <nav className="si-topnav" aria-label="Portal navigation">
            {navItems.map(([path, label, icon]) => {
              const section = sectionFromPath(path);
              return (
                <button
                  key={path}
                  className={activeSection === section ? "si-nav-pill active" : "si-nav-pill"}
                  onClick={() => goToSection(section)}
                  type="button"
                >
                  {icon}
                  <span>{label}</span>
                </button>
              );
            })}
          </nav>

          <Flex className="si-topbar-actions" align="center" gap={12}>
            <Input
              className="analytics-search si-search"
              prefix={<SearchOutlined />}
              placeholder="Search issues, entities, locations..."
              value={search}
              onChange={(event) => onSearchChange(event.target.value)}
              onPressEnter={(event) => onSearchChange(event.currentTarget.value)}
              allowClear
            />
            <span className="updated-label si-refresh-label">
              <ReloadOutlined /> Live
            </span>
            <Button
              className="si-menu-button"
              icon={<MenuOutlined />}
              aria-label="Buka menu portal"
              onClick={() => setMobileMenuOpen(true)}
            />
            <Dropdown
              menu={{
                items: [
                  { key: "settings", icon: <SettingOutlined />, label: "Pengaturan" },
                  { key: "logout", danger: true, disabled: logoutLoading, icon: <LogoutOutlined />, label: "Keluar" },
                ],
                onClick: ({ key }) => {
                  if (key === "settings") {
                    setSettingsOpen(true);
                  }
                  if (key === "logout") {
                    onLogout();
                  }
                },
              }}
              trigger={["click"]}
            >
              <button className="si-avatar-button" type="button" aria-label="Open user menu">
                <Avatar src={currentUser.picture_url}>{displayName.slice(0, 1).toUpperCase()}</Avatar>
              </button>
            </Dropdown>
          </Flex>
        </Flex>
      </Layout.Header>

      <nav className="si-mobile-tabs" aria-label="Mobile portal navigation">
        {navItems.map(([path, label]) => {
          const section = sectionFromPath(path);
          const mobileLabel = label === "Geographic" ? "Geo" : label;

          return (
            <button
              key={path}
              className={activeSection === section ? "si-mobile-tab active" : "si-mobile-tab"}
              onClick={() => goToSection(section)}
              type="button"
            >
              {mobileLabel}
            </button>
          );
        })}
      </nav>

      <Layout.Content className="analytics-content si-content">
        <Flex className="analytics-header si-page-header" gap={16} align="flex-start" justify="space-between" wrap>
          <div>
            <Typography.Title level={1}>{pageTitle}</Typography.Title>
            <Typography.Text type="secondary">
              Early detection, geographic context, audience response, and evidence in one public portal.
            </Typography.Text>
          </div>
          <Input
            className="analytics-search si-mobile-search"
            prefix={<SearchOutlined />}
            placeholder="Search issues, entities, locations..."
            value={search}
            onChange={(event) => onSearchChange(event.target.value)}
            onPressEnter={(event) => onSearchChange(event.currentTarget.value)}
            allowClear
          />
        </Flex>

        {children}
      </Layout.Content>

      <Drawer
        className="si-mobile-drawer"
        title="Menu Portal"
        placement="right"
        width={300}
        open={mobileMenuOpen}
        onClose={() => setMobileMenuOpen(false)}
      >
        <div className="mobile-drawer-user">
          <Avatar src={currentUser.picture_url}>{displayName.slice(0, 1).toUpperCase()}</Avatar>
          <div>
            <strong>{displayName}</strong>
            <span>{currentUser.email}</span>
          </div>
        </div>
        <nav className="mobile-drawer-nav" aria-label="Mobile portal actions">
          <button type="button" onClick={() => navigateLandingSectionFromMobileMenu("#preview")}>
            <UnorderedListOutlined />
            <span>Public Conversation</span>
          </button>
          <button type="button" onClick={() => navigateLandingSectionFromMobileMenu("#capabilities")}>
            <EnvironmentOutlined />
            <span>High Engagement / Comments</span>
          </button>
          <button type="button" onClick={() => navigateLandingSectionFromMobileMenu("#about")}>
            <HomeOutlined />
            <span>About / Methodology</span>
          </button>
          <div className="mobile-drawer-divider" aria-hidden="true" />
          <button type="button" onClick={navigateHomeFromMobileMenu}>
            <HomeOutlined />
            <span>Landing Page</span>
          </button>
          <button type="button" disabled>
            <ReloadOutlined />
            <span>Live</span>
          </button>
          <button type="button" onClick={openSettings}>
            <SettingOutlined />
            <span>Profile</span>
          </button>
          <button className="danger" type="button" onClick={logoutFromMobileMenu} disabled={logoutLoading}>
            <LogoutOutlined />
            <span>Keluar</span>
          </button>
        </nav>
      </Drawer>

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
