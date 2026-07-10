import type { PlatformName, SocialTargetAccount } from "../../../lib/api";
import PlatformTargetAccountsPageComponent from "../components/PlatformTargetAccountsPage";

export type PlatformTargetAccountsPageProps = {
  platform: PlatformName;
  targets: SocialTargetAccount[];
  onRefreshTargets: () => Promise<void>;
};

export default function PlatformTargetAccountsPage(props: PlatformTargetAccountsPageProps) {
  return (
    <section className="mb-7">
      <div className="mb-4 flex flex-col items-stretch justify-between gap-5 lg:flex-row lg:items-end">
        <div>
          <p className="mini-label">Targets</p>
          <h3 className="m-0">Profile target registry</h3>
        </div>
        <p className="section-copy">
          Kelola daftar account target untuk platform aktif yang akan dipakai sebagai sumber dropdown di mode profile posts.
        </p>
      </div>

      <PlatformTargetAccountsPageComponent {...props} />
    </section>
  );
}
