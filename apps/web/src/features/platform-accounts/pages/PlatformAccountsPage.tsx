import type { PlatformName, SocialAccount } from "../../../lib/api";
import PlatformAccountsPageComponent from "../components/PlatformAccountsPage";

export type PlatformAccountsPageProps = {
  accounts: SocialAccount[];
  platform: PlatformName;
  selectedAccountId: string;
  onSelectAccount: (accountId: string) => Promise<void>;
  onRefreshAccounts: () => Promise<void>;
};

export default function PlatformAccountsPage(props: PlatformAccountsPageProps) {
  return (
    <section className="mb-7">
      <div className="mb-4 flex flex-col items-stretch justify-between gap-5 lg:flex-row lg:items-end">
        <div>
          <p className="mini-label">Accounts</p>
          <h3 className="m-0">Multi-account session control</h3>
        </div>
        <p className="section-copy">
          Kelola login, session state, dan pemilihan account aktif untuk platform yang sedang dipakai.
        </p>
      </div>

      <PlatformAccountsPageComponent {...props} />
    </section>
  );
}
