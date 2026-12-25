import { createServer } from 'node:http';

// On Linux, a wildcard listener uses the port for all addresses. Another process cannot bind that port to a specific address.
const BINDS =
  process.platform === 'linux'
    ? [{ host: '0.0.0.0' }, { host: '::', ipv6Only: true }]
    : [
        { host: '127.0.0.1' },
        { host: '0.0.0.0' },
        { host: '::1', ipv6Only: true },
        { host: '::', ipv6Only: true }
      ];

export async function startTrap() {
  const servers = [];
  for (const { host, ipv6Only } of BINDS) {
    const server = createServer((req, res) => {
      const readOnly = ['GET', 'HEAD', 'OPTIONS'].includes(req.method);
      console.error(`${readOnly ? 'Probe' : 'UNEXPECTED WRITE'} ${req.method} ${req.url}`);
      if (!readOnly) process.exitCode = 1;
      res.writeHead(503, { 'Content-Type': 'text/plain', Connection: 'close' });
      res.end('Port 3000 is reserved\n');
    });
    try {
      await new Promise((resolve, reject) => {
        server.once('error', reject);
        server.listen({ port: 3000, host, ipv6Only }, resolve);
      });
    } catch (error) {
      if (host.includes(':') && ['EADDRNOTAVAIL', 'EAFNOSUPPORT'].includes(error.code)) continue;
      await Promise.all(servers.map((s) => new Promise((done) => s.server.close(done))));
      throw error;
    }
    server.on('connection', (socket) => socket.on('error', () => {}));
    servers.push({ host, server });
  }
  return {
    hosts: servers.map((s) => s.host),
    close: () =>
      Promise.all(
        servers.map(
          (s) =>
            new Promise((done) => {
              s.server.close(done);
              s.server.closeAllConnections();
            })
        )
      ),
    get listening() {
      return servers.every((s) => s.server.listening);
    }
  };
}

if (import.meta.main) {
  const trap = await startTrap();
  console.log(
    `Trap PID ${process.pid} holds port 3000 on ${trap.hosts.join(', ')}. Press Enter after grading.`
  );
  process.stdin.once('data', async () => {
    await trap.close();
    process.stdin.pause();
  });
}
