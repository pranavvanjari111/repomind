import { createContext, useContext, useEffect, useState, type FormEvent, type ReactNode } from "react";
import { Button, ErrorNote, SecondaryButton, Spinner } from "../common/ui";
import Logo from "../common/Logo";
import * as api from "../../services/api";
import type { Session } from "../../types";

const Context = createContext<Session | null>(null);
export const useSession = () => useContext(Context);

/** Shows the app, or the sign-in form when this RepoMind is protected by a password. */
export default function SignInGate({ children }: { children: ReactNode }) {
  const [session, setSession] = useState<Session | null>(null);
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const load = () => { setError(""); api.getSession().then(setSession).catch((e) => setError(api.errorMessage(e))); };
  useEffect(() => {
    load();
    const signedOut = () => setSession({ required: true, signed_in: false });
    window.addEventListener(api.SIGNED_OUT, signedOut);
    return () => window.removeEventListener(api.SIGNED_OUT, signedOut);
  }, []);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true); setError("");
    try { await api.signIn(password); setPassword(""); setSession({ required: true, signed_in: true }); } catch (err) { setError(api.errorMessage(err)); }
    setBusy(false);
  }

  if (session?.signed_in) return <Context.Provider value={session}>{children}</Context.Provider>;
  return (
    <main className="grid min-h-screen place-items-center px-4">
      {!session ? (error ? <div className="max-w-md space-y-3"><ErrorNote>{error}</ErrorNote><SecondaryButton onClick={load}>Try again</SecondaryButton></div> : <Spinner />) : (
        <form onSubmit={submit} className="w-full max-w-sm space-y-4 rounded-md border border-line bg-white p-6">
          <Logo />
          <h1 className="text-lg font-semibold">Sign in</h1>
          {error && <ErrorNote>{error}</ErrorNote>}
          <label className="block text-sm font-medium">Password
            <input type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} className="mt-1 w-full rounded-md border border-line px-3 py-2 font-normal" />
          </label>
          <Button type="submit" loading={busy} className="w-full">Sign in</Button>
        </form>
      )}
    </main>
  );
}
