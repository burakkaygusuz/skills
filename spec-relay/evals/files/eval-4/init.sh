#!/bin/sh
# Start the server in the foreground. Set PORT to an available port when needed.
PORT="${PORT:-3000}" exec node server.js
