import { AuthGuard } from "@/components/layout/auth-guard";
import { BackendStatusBanner } from "@/components/layout/backend-status-banner";
import { MobileTopbar } from "@/components/layout/mobile-topbar";
import { PageTransition } from "@/components/layout/page-transition";
import { Sidebar } from "@/components/layout/sidebar";

export default function AppLayout({ children }: { children: React.ReactNode }) {
  return (
    <AuthGuard>
      <div className="flex h-dvh flex-col overflow-hidden bg-background">
        <BackendStatusBanner />
        <MobileTopbar />
        <div className="flex min-h-0 flex-1">
          <div className="hidden md:flex">
            <Sidebar />
          </div>
          <main id="main-content" className="min-h-0 flex-1 overflow-y-auto">
            <PageTransition>{children}</PageTransition>
          </main>
        </div>
      </div>
    </AuthGuard>
  );
}
