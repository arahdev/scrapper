import { Flex, Typography } from "antd";
import type {
  ExtractionConfig,
  PlatformName,
  SocialAccount,
  SocialTargetAccount,
} from "../../../lib/api";
import PlatformLab from "../components/PlatformLab";

const { Paragraph, Text, Title } = Typography;

export type PlatformLabPageProps = {
  accounts: SocialAccount[];
  platform: PlatformName;
  extractionConfigs: ExtractionConfig[];
  targets: SocialTargetAccount[];
  activeJobCount: number;
  selectedAccountId: string;
  onSelectAccount: (accountId: string) => Promise<void>;
  onRefreshConfigs: () => Promise<void>;
};

export default function PlatformLabPage(props: PlatformLabPageProps) {
  return (
    <section className="page-section">
      <Flex justify="space-between" align="end" gap={16} wrap className="section-header">
        <div>
          <Text className="eyebrow-text">Lab</Text>
          <Title level={3} className="section-title">
            Interactive scraping workspace
          </Title>
        </div>
        <Paragraph className="section-copy">
          Halaman ini khusus untuk eksperimen selector, pagination, dan preview hasil ekstraksi pada platform aktif.
        </Paragraph>
      </Flex>

      <PlatformLab {...props} />
    </section>
  );
}
