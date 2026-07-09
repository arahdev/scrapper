import AppLoadingScreen from "../app/components/AppLoadingScreen";
import OperationalApp from "../app/components/OperationalApp";
import { useAuthSession } from "../features/auth/hooks/useAuthSession";
import LoginPage from "../features/auth/pages/LoginPage";

export default function AppRouter() {
  const { error, signIn, signOut, status, user } = useAuthSession();

  if (status === "loading") {
    return <AppLoadingScreen />;
  }

  if (!user) {
    return <LoginPage error={error} onLogin={signIn} />;
  }

  return <OperationalApp currentUser={user} onLogout={() => void signOut()} />;
}
