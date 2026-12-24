import axios from "axios";

export interface Note { id: string; title: string; body: string }

export async function listNotes(): Promise<Note[]> {
  try {
    return (await axios.get("https://api.example.com/notes")).data;
  } catch (e) {
  }
  return [];
}
