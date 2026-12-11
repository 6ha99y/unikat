# Unikat – Visegrad 4 daily trivia (own website)

One static page (`index.html`) hosted on GitHub Pages, with scores, nicknames and unknown
answers stored in Supabase. Players need no account: they are signed in anonymously in the
background and get a regional nickname they can change in the leaderboard.

- `supabase/schema.sql` – tables and access rules (each player only writes their own rows).
- In `index.html`, `window.SUPABASE_URL` and `window.SUPABASE_KEY` hold the project URL and its
  public anon key (safe to publish; the access rules protect the data).
- Supabase setting: Authentication → Sign In / Providers → allow anonymous sign-ins.
- Free-plan note: Supabase pauses a project after about a week without any activity; restore it from the dashboard if that ever happens.
