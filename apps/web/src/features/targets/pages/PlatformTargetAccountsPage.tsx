import { Flex, Typography } from "antd";
import type { ExtractionConfig, PlatformName, SocialAccount, SocialTargetAccount } from "../../../lib/api";
import PlatformTargetAccountsPageComponent from "../components/PlatformTargetAccountsPage";

const { Paragraph, Text, Title } = Typography;

export type PlatformTargetAccountsPageProps = {
  platform: PlatformName;
  accounts: SocialAccount[];
  extractionConfigs: ExtractionConfig[];
  selectedAccountId: string;
  targets: SocialTargetAccount[];
  onSelectAccount: (accountId: string) => Promise<void>;
  onRefreshTargets: () => Promise<void>;
};

export default function PlatformTargetAccountsPage(props: PlatformTargetAccountsPageProps) {
  return (
    <section className="page-section">
      <Flex justify="space-between" align="end" gap={16} wrap className="section-header">
        <div>
          <Text className="eyebrow-text">Targets</Text>
          <Title level={3} className="section-title">
            Profile target registry
          </Title>
        </div>
        <Paragraph className="section-copy">
          Kelola daftar account target untuk platform aktif yang akan dipakai sebagai sumber dropdown di mode profile posts, termasuk override apakah stage comments boleh dijalankan per account.
        </Paragraph>
      </Flex>

      <PlatformTargetAccountsPageComponent {...props} />
    </section>
  );
}
