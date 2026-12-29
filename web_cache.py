"""Online-only user bundle: revalidate resources and retire legacy workers."""
import hashlib
from pathlib import Path

from fastapi.staticfiles import StaticFiles

# Keep this URL alive: browsers with the old worker check it for updates.
RETIRE_WORKER = """self.addEventListener('install', event => {
  event.waitUntil(self.skipWaiting());
});
self.addEventListener('activate', event => {
  event.waitUntil((async () => {
    await self.clients.claim();
    await self.registration.unregister();
    const windows = await self.clients.matchAll({type: 'window'});
    for (const client of windows) {
      if (client.url.startsWith(self.registration.scope)) {
        client.navigate(client.url).catch(() => {});
      }
    }
  })());
});
"""


def prepare_user_bundle(directory: Path):
    # The existing custom Flutter bootstrap does not register a worker.
    # Replace any generated legacy worker with an update that retires itself.
    (directory / "flutter_service_worker.js").write_text(RETIRE_WORKER, encoding="utf-8")
    bootstrap = directory / "flutter_bootstrap.js"
    main = directory / "main.dart.js"
    version = hashlib.sha256(main.read_bytes()).hexdigest()[:16]
    code = bootstrap.read_text(encoding="utf-8")
    code = code.replace('"main.dart.js"', f'"main.dart.js?v={version}"')
    bootstrap.write_text(code, encoding="utf-8")
    index = directory / "index.html"
    html = index.read_text(encoding="utf-8")
    for name in ("google_map.js", "flutter_bootstrap.js"):
        digest = hashlib.sha256((directory / name).read_bytes()).hexdigest()[:16]
        html = html.replace(f'"{name}"', f'"{name}?v={digest}"')
    index.write_text(html, encoding="utf-8")


class UserStaticFiles(StaticFiles):
    async def get_response(self, path, scope):
        response = await super().get_response(path, scope)
        # ETag/Last-Modified still allow 304 for unchanged images and fonts.
        response.headers["Cache-Control"] = "no-cache, must-revalidate"
        response.headers["CDN-Cache-Control"] = "no-store"
        return response
