# Bookmarks API

This small HTTP API stores links in memory. It requires Node and no other dependencies.

- Use `node server.js` to start the server. If `PORT` has a value, listen on that port. Otherwise, listen on port 3000.
- Use `POST /bookmarks` with JSON `{"url": "...", "title": "..."}` to save a bookmark. Return the bookmark with a unique numeric `id`. If `url` is missing, return 400.
- `GET /bookmarks` returns all bookmarks as a JSON array.
- `DELETE /bookmarks/:id` removes one bookmark. If the bookmark does not exist, return 404.
- `GET /bookmarks?tag=x` returns only bookmarks that have the tag `x`. A bookmark may have an optional `tags` array.
