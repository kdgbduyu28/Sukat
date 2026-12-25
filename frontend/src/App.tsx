import { QueryCache, QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useState, type ReactNode } from "react";
import { ApiError, UnauthorizedError } from "./api";
import { AuthProvider, useAuth } from "./auth";
import { AboutPage } from "./components/AboutPage";
import { AppShell } from "./components/AppShell";
import { BrandPage } from "./components/BrandPage";
import { BrandsPage } from "./components/BrandsPage";
import { ComparePage } from "./components/ComparePage";
import { CrosstabPage } from "./components/CrosstabPage";
import { DataPage } from "./components/DataPage";
import { DevelopersPage } from "./components/DevelopersPage";
import { InsightsPage } from "./components/InsightsPage";
import { MarketPage } from "./components/MarketPage";
import { VerbatimsPage } from "./components/VerbatimsPage";
import { VersusPage } from "./components/VersusPage";
import { Dashboard } from "./components/Dashboard";
import { Login } from "./components/Login";
import { SavedPage } from "./components/SavedPage";
import { SwitchingPage } from "./components/SwitchingPage";
import { SystemPage } from "./components/SystemPage";
import { useMeta } from "./hooks";
import { usePageTitle } from "./pages";
import { linkProps, useLocation } from "./router";
import type { Meta } from "./types";

// These draw their own visible h1; the others get one only screen readers see.
const OWN_HEADING = /^\/(saved|system|brands\/[a-z0-9-]+\/?)$/;

/** Every page has exactly one h1, whether it's loading, failed or drawn. */
function Page({ title, children }: { title?: string; children: ReactNode }) {
  return (
    <>
      {title && <h1 className="sr-only">{title}</h1>}
      <div className="space-y-4">{children}</div>
    </>
  );
}

function Pages() {
  const { path } = useLocation();
  const title = usePageTitle();
  const meta = useMeta();
  if (meta.error) {
    return (
      <Page title={title}>
        <p role="alert" className="card text-sm text-red-600 dark:text-red-400">Couldn't reach the API. The free server may be waking up; reload in a minute.</p>
      </Page>
    );
  }
  if (!meta.data) {
    return (
      <Page title={title}>
        <p role="status" className="muted p-4 text-sm">Loading… (the free server can take a minute to wake up)</p>
      </Page>
    );
  }
  return (
    <Page title={OWN_HEADING.test(path) ? undefined : title}>
      <CurrentPage path={path} meta={meta.data} />
    </Page>
  );
}

/** Which page to show for the current address. */
function CurrentPage({ path, meta }: { path: string; meta: Meta }) {
  const brand = path.match(/^\/brands\/([a-z0-9-]+)\/?$/);
  if (path === "/") return <Dashboard meta={meta} />;
  if (path === "/brands" || path === "/brands/") return <BrandsPage meta={meta} />;
  if (brand) return <BrandPage key={brand[1]} meta={meta} slug={brand[1]} />;
  if (path === "/compare") return <ComparePage meta={meta} />;
  if (path === "/crosstab") return <CrosstabPage meta={meta} />;
  if (path === "/comments") return <VerbatimsPage meta={meta} />;
  if (path === "/versus") return <VersusPage meta={meta} />;
  if (path === "/market") return <MarketPage meta={meta} />;
  if (path === "/insights") return <InsightsPage meta={meta} />;
  if (path === "/switching") return <SwitchingPage meta={meta} />;
  if (path === "/system") return <SystemPage />;
  if (path === "/developers") return <DevelopersPage />;
  if (path === "/data") return <DataPage meta={meta} />;
  if (path === "/saved") return <SavedPage />;
  return (
    <p className="card text-sm">
      Page not found. <a {...linkProps("/")} className="link-inline">Back to the dashboard</a>
    </p>
  );
}

function Root() {
  const { token, logout } = useAuth();
  const { path } = useLocation();
  const [queryClient] = useState(
    () =>
      new QueryClient({
        // Any request rejected as unauthorised (expired or revoked token)
        // signs the user out, which shows the login form again.
        queryCache: new QueryCache({
          onError: (error) => {
            if (error instanceof UnauthorizedError) logout();
          },
        }),
        defaultOptions: {
          queries: {
            staleTime: 60_000,
            // Retrying a 400 or 401 can't succeed; only retry network hiccups.
            retry: (count, error) =>
              !(error instanceof UnauthorizedError || error instanceof ApiError) && count < 2,
          },
        },
      }),
  );

  return (
    <QueryClientProvider client={queryClient}>
      {path === "/about" ? (
        <AboutPage />
      ) : token ? (
        <AppShell>
          <Pages />
        </AppShell>
      ) : (
        <Login />
      )}
    </QueryClientProvider>
  );
}

export default function App() {
  return (
    <AuthProvider>
      <Root />
    </AuthProvider>
  );
}
