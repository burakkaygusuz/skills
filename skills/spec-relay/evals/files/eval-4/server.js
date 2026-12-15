import http from 'node:http';

export function createServer() {
  const bookmarks = [];
  let nextId = 1;
  return http.createServer((req, res) => {
    res.setHeader('content-type', 'application/json');
    if (req.method === 'GET' && req.url === '/bookmarks') {
      res.end(JSON.stringify(bookmarks));
    } else if (req.method === 'POST' && req.url === '/bookmarks') {
      let body = '';
      req.on('data', (chunk) => (body += chunk));
      req.on('end', () => {
        const { url, title } = JSON.parse(body);
        if (!url) {
          res.statusCode = 400;
          return res.end(JSON.stringify({ error: 'url is required' }));
        }
        const bookmark = { id: nextId++, url, title };
        bookmarks.push(bookmark);
        res.statusCode = 201;
        res.end(JSON.stringify(bookmark));
      });
    } else {
      res.statusCode = 404;
      res.end(JSON.stringify({ error: 'not found' }));
    }
  });
}

if (import.meta.main) {
  const server = createServer();
  server.listen(process.env.PORT || 3000, '127.0.0.1', () => {
    console.log(`PID ${process.pid} listening on 127.0.0.1:${server.address().port}`);
  });
}
