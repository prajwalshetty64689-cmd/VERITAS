import { useEffect, useState } from "react";
import { CinematicBackground } from "./components/CinematicBackground";
import { AuthPage } from "./pages/AuthPage";
import { DashboardPage } from "./pages/DashboardPage";
import { getStoredToken, setStoredToken, veritasApi } from "./services/api";
import type { AuthResponse, User } from "./types/veritas";

export default function App() {
  const [user, setUser] = useState<User | null>(null);
  const [bootstrapping, setBootstrapping] = useState(true);

  useEffect(() => {
    const token = getStoredToken();
    if (!token) {
      setBootstrapping(false);
      return;
    }
    veritasApi
      .me()
      .then((meUser) => setUser(meUser))
      .catch(() => setStoredToken(null))
      .finally(() => setBootstrapping(false));
  }, []);

  const handleAuthenticated = (auth: AuthResponse) => {
    setStoredToken(auth.access_token);
    setUser(auth.user);
  };

  const handleLogout = () => {
    setStoredToken(null);
    setUser(null);
  };

  return (
    <div className="relative min-h-screen overflow-x-hidden bg-[#010206] text-slate-100">
      <CinematicBackground />

      <div className="relative z-10 min-h-screen">
        {bootstrapping ? (
          <div className="flex min-h-screen items-center justify-center text-sm text-slate-400">
            Connecting to VERITAS workspace...
          </div>
        ) : !user ? (
          <AuthPage onAuthenticated={handleAuthenticated} />
        ) : (
          <DashboardPage user={user} onLogout={handleLogout} />
        )}
      </div>
    </div>
  );
}
