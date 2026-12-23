const express = require('express');
const { Pool } = require('pg');

// Fail fast: the password must come from the environment, never from the image.
if (!process.env.DB_PASSWORD) {
  console.error('FATAL: DB_PASSWORD is not set. Pass it with -e or an env file.');
  process.exit(1);
}

const pool = new Pool({
  host: process.env.DB_HOST || 'db',
  port: Number(process.env.DB_PORT || 5432),
  database: process.env.DB_NAME || 'appdb',
  user: process.env.DB_USER || 'appuser',
  password: process.env.DB_PASSWORD,
  connectionTimeoutMillis: 3000,
});
pool.on('error', (e) => console.error('pool error:', e.message));

// Keep trying until the database is reachable, instead of crashing.
async function initDb() {
  for (;;) {
    try {
      await pool.query(
        'CREATE TABLE IF NOT EXISTS notes (id SERIAL PRIMARY KEY, text TEXT NOT NULL, created_at TIMESTAMPTZ DEFAULT now())'
      );
      console.log('database ready');
      return;
    } catch (e) {
      console.log('waiting for database: ' + e.message);
      await new Promise((r) => setTimeout(r, 3000));
    }
  }
}
initDb();

const app = express();
app.use(express.json());

// Liveness only: says the process is running, not that the database works.
app.get('/health', (_req, res) => res.json({ status: 'alive' }));

app.get('/api/health', async (_req, res) => {
  try {
    await pool.query('SELECT 1');
    res.json({ status: 'ok', database: 'connected' });
  } catch (e) {
    res.status(503).json({ status: 'degraded', database: 'unreachable' });
  }
});

// Shows which client details reach the backend through the proxy.
app.get('/api/whoami', (req, res) => {
  res.json({
    remote_addr: req.socket.remoteAddress,
    x_real_ip: req.headers['x-real-ip'] || null,
    x_forwarded_for: req.headers['x-forwarded-for'] || null,
    x_forwarded_proto: req.headers['x-forwarded-proto'] || null,
    host: req.headers['host'],
  });
});

app.get('/api/notes', async (_req, res) => {
  try {
    const r = await pool.query('SELECT id, text, created_at FROM notes ORDER BY id');
    res.json(r.rows);
  } catch (e) {
    res.status(503).json({ error: 'database unavailable' });
  }
});

app.post('/api/notes', async (req, res) => {
  const text = (req.body && req.body.text || '').toString().trim();
  if (!text) return res.status(400).json({ error: 'text is required' });
  try {
    const r = await pool.query('INSERT INTO notes (text) VALUES ($1) RETURNING id, text', [text.slice(0, 200)]);
    res.status(201).json(r.rows[0]);
  } catch (e) {
    res.status(503).json({ error: 'database unavailable' });
  }
});

const port = Number(process.env.PORT || 5000);
app.listen(port, '0.0.0.0', () => console.log('backend listening on ' + port));
