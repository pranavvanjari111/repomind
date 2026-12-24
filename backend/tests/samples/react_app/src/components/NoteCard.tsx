import type { Note } from "../services/notes";

export default function NoteCard({ note }: { note: Note }) {
  return (
    <article>
      <h2>{note.title}</h2>
      <div dangerouslySetInnerHTML={{ __html: note.body }} />
    </article>
  );
}
