import { Link } from "react-router-dom";
import { signOut } from "../../services/api";
import Logo from "../common/Logo";
import { useSession } from "./SignInGate";

export default function TopBar() {
  const session = useSession();
  return (
    <header className="border-b border-line bg-white">
      <div className="mx-auto flex h-14 max-w-3xl items-center justify-between px-4">
        <Link to="/" aria-label="RepoMind home"><Logo /></Link>
        {session?.required && <button onClick={() => signOut()} className="text-sm text-muted hover:text-ink">Sign out</button>}
      </div>
    </header>
  );
}
