import type {
  ExtractionConfig,
  PlatformName,
  SocialAccount,
  SocialTargetAccount,
} from "../../../lib/api";
import PlatformLab from "../components/PlatformLab";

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
    <section className="mb-7">
      <div className="mb-4 flex flex-col items-stretch justify-between gap-5 lg:flex-row lg:items-end">
        <div>
          <p className="mini-label">Lab</p>
          <h3 className="m-0">Interactive scraping workspace</h3>
        </div>
        <p className="section-copy">
          Halaman ini khusus untuk eksperimen selector, pagination, dan preview hasil ekstraksi pada platform aktif.
        </p>
      </div>

      <PlatformLab {...props} />
    </section>
  );
}
