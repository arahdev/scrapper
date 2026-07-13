import { Flex, Typography } from "antd";
import type { PlatformName, SocialAccount } from "../../../lib/api";
import PlatformAccountsPageComponent from "../components/PlatformAccountsPage";

const { Paragraph, Text, Title } = Typography;

export type PlatformAccountsPageProps = {
  accounts: SocialAccount[];
  platform: PlatformName;
  selectedAccountId: string;
  onSelectAccount: (accountId: string) => Promise<void>;
  onRefreshAccounts: () => Promise<void>;
};

export default function PlatformAccountsPage(props: PlatformAccountsPageProps) {
  return (
    <section className="page-section">
      <Flex justify="space-between" align="end" gap={16} wrap className="section-header">
        <div>
          <Text className="eyebrow-text">Accounts</Text>
          <Title level={3} className="section-title">
            Multi-account session control
          </Title>
        </div>
        <Paragraph className="section-copy">
          Kelola login, session state, dan pemilihan account aktif untuk platform yang sedang dipakai.
        </Paragraph>
      </Flex>

      <PlatformAccountsPageComponent {...props} />
    </section>
  );
}
