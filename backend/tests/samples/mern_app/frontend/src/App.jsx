import { useState } from "react";
import { login } from "./api/client";

export default function App() {
  const [email, setEmail] = useState("");
  return (
    <form onSubmit={(e) => { e.preventDefault(); login(email); }}>
      <input value={email} onChange={(e) => setEmail(e.target.value)} />
      <button>Log in</button>
    </form>
  );
}
