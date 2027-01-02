#!/bin/sh
node prepare.js
PORT="${PORT:-3000}" exec node server.js
