import {
  DownOutlined,
  LogoutOutlined,
  MenuUnfoldOutlined,
  MoonOutlined,
  SunOutlined,
  UserOutlined,
} from "@ant-design/icons";
import { Avatar, Button, Dropdown, Flex, Grid, Select, Space, Tooltip, Typography } from "antd";
import type { MenuProps } from "antd";

import type { AuthUser, PlatformName, SocialPlatform } from "../../lib/api";
import { platformLabel, type PageId } from "../../lib/app-helpers";
import { useThemeMode } from "../providers/ThemeModeProvider";

const { Text } = Typography;
const { useBreakpoint } = Grid;

type TopBarProps = {
  activePage: PageId;
  activePlatform: PlatformName;
  currentUser: AuthUser;
  healthEnvironment: string | null;
  healthStatus: string | null;
  onLogout: () => void;
  onRefreshData: () => Promise<void>;
  onSetActivePlatform: (platform: PlatformName) => void;
  onToggleSidebar: () => void;
  platforms: SocialPlatform[];
};

export default function TopBar({
  activePage,
  activePlatform,
  currentUser,
  healthEnvironment,
  healthStatus,
  onLogout,
  onRefreshData,
  onSetActivePlatform,
  onToggleSidebar,
  platforms,
}: TopBarProps) {
  const screens = useBreakpoint();
  const { mode, toggleMode } = useThemeMode();
  const isDesktop = Boolean(screens.lg);
  const isTabletUp = Boolean(screens.md);
  const activePlatformLabel = platformLabel(activePlatform, platforms);
  const userLabel = currentUser.display_name || currentUser.email;

  const userMenuItems: MenuProps["items"] = [
    {
      key: "identity",
      disabled: true,
      label: (
        <div className="topbar-user-menu">
          <Text strong>{userLabel}</Text>
          <Text type="secondary">{currentUser.role}</Text>
          <Text type="secondary">{currentUser.email}</Text>
        </div>
      ),
    },
    {
      key: "theme",
      icon: mode === "light" ? <MoonOutlined /> : <SunOutlined />,
      label: mode === "light" ? "Aktifkan dark mode" : "Aktifkan light mode",
      onClick: toggleMode,
    },
    {
      key: "logout",
      danger: true,
      icon: <LogoutOutlined />,
      label: "Logout",
      onClick: onLogout,
    },
  ];

  return (
    <div className="topbar-shell">
      <Flex justify="space-between" align="center" gap={12} className="topbar-inner">
        <div className="topbar-leading">
          {!isDesktop ? (
            <Button icon={<MenuUnfoldOutlined />} onClick={onToggleSidebar}>
              Menu
            </Button>
          ) : (
            <div className="topbar-leading-spacer" aria-hidden="true" />
          )}
        </div>

        <Space wrap size="middle" className="topbar-actions">
          {activePage !== "user-management" ? (
            <Select
              className="platform-switcher topbar-platform-switcher"
              value={activePlatform}
              onChange={(value) => onSetActivePlatform(value as PlatformName)}
              options={platforms.map((platform) => ({
                value: platform.name,
                label: platform.display_name,
              }))}
            />
          ) : null}
          <Tooltip title={mode === "light" ? "Aktifkan dark mode" : "Aktifkan light mode"}>
            <Button
              shape="circle"
              icon={mode === "light" ? <MoonOutlined /> : <SunOutlined />}
              onClick={toggleMode}
              aria-label={mode === "light" ? "Aktifkan dark mode" : "Aktifkan light mode"}
            />
          </Tooltip>
          <Dropdown menu={{ items: userMenuItems }} trigger={["click"]} placement="bottomRight">
            <Button
              className={`topbar-user-trigger ${isTabletUp ? "" : "topbar-user-trigger-compact"}`.trim()}
              aria-label="Open user menu"
            >
              <Space size={10}>
                {!isTabletUp ? <UserOutlined /> : null}
                {isTabletUp ? <Avatar size={32} icon={<UserOutlined />} /> : null}
                {isTabletUp ? (
                  <span className="topbar-user-copy">
                    <span className="topbar-user-name">{userLabel}</span>
                    <span className="topbar-user-role">{currentUser.role}</span>
                  </span>
                ) : null}
                {isTabletUp ? <DownOutlined className="topbar-user-caret" /> : null}
              </Space>
            </Button>
          </Dropdown>
        </Space>
      </Flex>
    </div>
  );
}
