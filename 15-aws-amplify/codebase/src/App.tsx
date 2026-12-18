import { useEffect, useState } from 'react';
import { Authenticator } from '@aws-amplify/ui-react';
import { generateClient } from 'aws-amplify/data';
import type { Schema } from '../amplify/data/resource';

const client = generateClient<Schema>();

type NoteItem = Schema['Note']['type'];

export default function App() {
  const [notes, setNotes] = useState<NoteItem[]>([]);
  const [title, setTitle] = useState('');
  const [content, setContent] = useState('');
  const [summary, setSummary] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadNotes = async () => {
    try {
      const { data } = await client.models.Note.list();
      setNotes(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load notes.');
    }
  };

  useEffect(() => {
    void loadNotes();
  }, []);

  const handleCreateNote = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!title.trim() || !content.trim()) return;
    setError(null);

    try {
      await client.models.Note.create({ title: title.trim(), content: content.trim() });
      setTitle('');
      setContent('');
      await loadNotes();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to save note.');
    }
  };

  const runSummary = async (input: string) => {
    setError(null);
    try {
      const { data } = await client.queries.summarize({ text: input });
      setSummary(data ?? null);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to summarize text.');
    }
  };

  return (
    <Authenticator>
      {({ signOut, user }) => (
        <main style={{ maxWidth: 680, margin: '40px auto', fontFamily: 'system-ui, sans-serif', padding: '0 16px' }}>
          <header style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
            <h1>AI Notes (Amplify Gen 2)</h1>
            <button onClick={signOut}>Sign out ({user?.signInDetails?.loginId})</button>
          </header>

          {error && <p style={{ color: '#b91c1c' }}>{error}</p>}

          <form onSubmit={handleCreateNote} style={{ display: 'grid', gap: 10, margin: '20px 0' }}>
            <input
              placeholder="Note title"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              required
            />
            <textarea
              placeholder="Write your note content..."
              rows={4}
              value={content}
              onChange={(e) => setContent(e.target.value)}
              required
            />
            <button type="submit">Save Note</button>
          </form>

          {summary && (
            <section style={{ padding: 12, background: '#f1f5f9', borderRadius: 6, marginBottom: 16 }}>
              <strong>Summary:</strong> {summary}
            </section>
          )}

          <ul style={{ listStyle: 'none', padding: 0, display: 'grid', gap: 12 }}>
            {notes.map((note) => (
              <li key={note.id} style={{ border: '1px solid #cbd5e1', borderRadius: 6, padding: 12 }}>
                <h3 style={{ margin: '0 0 6px' }}>{note.title}</h3>
                <p style={{ margin: '0 0 10px' }}>{note.content}</p>
                <button type="button" onClick={() => void runSummary(note.content)}>
                  Summarize with Lambda
                </button>
              </li>
            ))}
          </ul>
        </main>
      )}
    </Authenticator>
  );
}
