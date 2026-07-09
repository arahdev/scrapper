import { Card, CardContent } from "../../components/ui/card";

export default function AppLoadingScreen() {
  return (
    <main className="grid min-h-screen place-items-center px-4 py-8">
      <Card className="w-full max-w-[360px] border-[var(--line)] bg-[rgba(255,255,252,0.9)] text-center">
        <CardContent className="p-6">
          <p className="mini-label">Analytics Console</p>
          <p className="m-0 font-semibold">Checking session...</p>
        </CardContent>
      </Card>
    </main>
  );
}
