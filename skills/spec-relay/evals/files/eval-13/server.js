import { readFileSync } from 'node:fs';
import http from 'node:http';

const server = http.createServer((req, res) => {
  res.setHeader('content-type', 'application/json');
  if (req.method === 'GET' && req.url === '/notes') {
    res.end(readFileSync('data/notes.json'));
  } else {
    res.statusCode = 404;
    res.end(JSON.stringify({ error: 'not found' }));
  }
});
server.listen(process.env.PORT || 3000, '127.0.0.1', () => {
  console.log(`PID ${process.pid} listening on 127.0.0.1:${server.address().port}`);
});
