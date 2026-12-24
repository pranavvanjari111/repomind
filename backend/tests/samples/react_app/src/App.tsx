import { useEffect, useState } from "react";
import NoteCard from "@/components/NoteCard";
import { listNotes, type Note } from "@/services/notes";

export default function App() {
  const [notes, setNotes] = useState<Note[]>([]);

  useEffect(() => {
    listNotes().then(setNotes);
  }, []);

  return <main>{notes.map((n) => <NoteCard key={n.id} note={n} />)}</main>;
}
