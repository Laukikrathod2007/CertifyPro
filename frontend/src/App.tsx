import { useEffect } from "react";
import { createBrowserRouter, Navigate, Outlet, RouterProvider, useLocation } from "react-router-dom";
import { AuthProvider, useAuth } from "./auth/AuthContext";
import { FeedbackProvider } from "./components/Feedback";
import { BrandMark } from "./components/Icon";
import { Shell } from "./components/Shell";
import { AuthScreen } from "./features/auth/AuthScreen";
import { Certificates } from "./features/certificates/Certificates";
import { Send } from "./features/delivery/Send";
import { Import } from "./features/import/Import";
import { Overview } from "./features/overview/Overview";
import { RecipientsList } from "./features/recipients/RecipientsList";
import { Settings } from "./features/settings/Settings";
import { Studio } from "./features/studio/Studio";
import { WorkspaceProvider } from "./lib/workspace";

const titles: Record<string, string> = {
  "/": "Overview",
  "/editor": "Design",
  "/upload": "Import",
  "/email-queue": "Send",
  "/participants": "Recipients",
  "/certificates": "Certificates",
  "/settings": "Settings",
};

function Gate() {
  const { phase } = useAuth();
  const location = useLocation();
  useEffect(() => {
    const page = phase === "ready" ? titles[location.pathname] ?? "CertifyPro" : location.pathname === "/reset-password" ? "Reset password" : "Sign in";
    document.title = `${page} · CertifyPro`;
  }, [location.pathname, phase]);

  if (phase === "checking") {
    return (
      <div style={{ minHeight: "100svh", display: "grid", placeItems: "center" }} aria-busy="true" aria-label="Loading CertifyPro">
        <BrandMark className="brand-mark" />
      </div>
    );
  }
  if (phase !== "ready") return <AuthScreen />;
  // /setup is the first-run address; once signed in it has nothing left to do.
  if (location.pathname === "/setup") return <Navigate to="/" replace />;
  return (
    <WorkspaceProvider>
      <Shell>
        <Outlet />
      </Shell>
    </WorkspaceProvider>
  );
}

const router = createBrowserRouter([
  {
    element: <Gate />,
    children: [
      { path: "/", element: <Overview /> },
      { path: "/setup", element: null },
      { path: "/editor", element: <Studio /> },
      { path: "/upload", element: <Import /> },
      { path: "/email-queue", element: <Send /> },
      { path: "/participants", element: <RecipientsList /> },
      { path: "/certificates", element: <Certificates /> },
      { path: "/settings", element: <Settings /> },
      { path: "*", element: <Navigate to="/" replace /> },
    ],
  },
]);

export function App() {
  return (
    <AuthProvider>
      <FeedbackProvider>
        <RouterProvider router={router} />
      </FeedbackProvider>
    </AuthProvider>
  );
}
