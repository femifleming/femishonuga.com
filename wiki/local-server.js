// Run "node local-server.js", then open http://localhost:8080 (Node 18+).
const http = require('http');
const fs = require('fs');
const path = require('path');
const traffic = require('./api/traffic.js');

http.createServer((req, res) => {
  const url = req.url.split('?')[0];
  if (url === '/api/traffic') return traffic(req, res);
  const name = url === '/' ? 'luftlinie.html' : url.slice(1);
  const file = path.resolve(__dirname, name);
  if (!file.startsWith(__dirname + path.sep) || !fs.existsSync(file) || !fs.statSync(file).isFile()) {
    res.statusCode = 404;
    return res.end('Not found');
  }
  if (file.endsWith('.html')) res.setHeader('Content-Type', 'text/html; charset=utf-8');
  fs.createReadStream(file).pipe(res);
}).listen(8080, '127.0.0.1', () => console.log('http://localhost:8080'));
