"""Guards the Docker packaging of the Mini App's hashed web assets.

The backend renders the Mini App shell and rewrites the stylesheet/script tags
to content-hashed asset names (``subscription_webapp.<hash>.css``). Those hashed
files are gitignored build artifacts, so the backend image only sees them if the
Dockerfile copies them in from the ``frontend-builder`` stage. Without that copy
the asset resolver falls back to the bare ``/subscription_webapp.css`` URL, which
never changes between deploys and is served ``no-store`` -- iOS WebViews cache it
aggressively and render a stale, broken-looking Mini App.

These checks fail loudly if a future Dockerfile refactor drops the copy or moves
the stages so the copy can no longer resolve.
"""

import re
import unittest
from pathlib import Path

DOCKERFILE_PATH = Path(__file__).resolve().parents[2] / "deploy" / "docker" / "Dockerfile"
DOCKERIGNORE_PATH = Path(__file__).resolve().parents[2] / ".dockerignore"
NGINX_CONF_PATH = (
    Path(__file__).resolve().parents[2] / "deploy" / "docker" / "frontend" / "nginx.conf"
)


class DockerWebappAssetTests(unittest.TestCase):
    def setUp(self) -> None:
        self.dockerfile = DOCKERFILE_PATH.read_text(encoding="utf-8")

    def test_backend_stage_copies_built_webapp_assets(self) -> None:
        self.assertRegex(
            self.dockerfile,
            r"COPY\s+(?:--link\s+)?--from=frontend-builder\s+\S*backend/bot/app/web/templates/"
            r"\s+\S*backend/bot/app/web/templates/",
            "backend image must copy the freshly built (hashed) webapp assets so the "
            "shell emits immutable, cache-busting asset URLs",
        )

    def test_frontend_builder_is_defined_before_backend_stage(self) -> None:
        builder_idx = self.dockerfile.find("AS frontend-builder")
        backend_idx = self.dockerfile.find("AS backend")
        self.assertNotEqual(builder_idx, -1, "frontend-builder stage is missing")
        self.assertNotEqual(backend_idx, -1, "backend stage is missing")
        self.assertLess(
            builder_idx,
            backend_idx,
            "frontend-builder must be defined before the backend stage that copies from it",
        )

    def test_frontend_builder_builds_the_webapp_assets(self) -> None:
        self.assertIn("npm run build:webapp", self.dockerfile)

    def test_docker_context_ignores_locally_generated_assets(self) -> None:
        dockerignore = DOCKERIGNORE_PATH.read_text(encoding="utf-8")

        for pattern in (
            "bot/app/web/templates/subscription_webapp_admin.*.*.js",
            "backend/bot/app/web/templates/subscription_webapp_admin.*.*.js",
            "backend/bot/app/web/templates/provider-logos/",
            "backend/bot/app/web/templates/fonts/",
            "backend/bot/app/web/templates/checkout-art/",
        ):
            self.assertIn(pattern, dockerignore)

    def test_frontend_nginx_serves_admin_split_chunks_immutably(self) -> None:
        nginx_conf = NGINX_CONF_PATH.read_text(encoding="utf-8")

        self.assertIn(
            r"^/subscription_webapp(_admin)?\.[A-Za-z0-9_.-]+\.[A-Za-z0-9_-]+\.js$",
            nginx_conf,
        )

    def test_frontend_nginx_serves_current_stylesheet_for_unknown_hash(self) -> None:
        # A backend from another build links a stylesheet hash this image lacks.
        nginx_conf = NGINX_CONF_PATH.read_text(encoding="utf-8")
        hashed_css = re.search(
            r"location ~\* \^/subscription_webapp\(_admin\)\?\\\.\(min\\\.\)\?"
            r"(?:\[0-9a-f\]){8}\\\.css\$ \{(?P<body>[^}]*)\}",
            nginx_conf,
        )
        self.assertIsNotNone(hashed_css, "hashed stylesheet location is missing")
        assert hashed_css is not None
        self.assertIn("try_files $uri /subscription_webapp$1.css;", hashed_css["body"])
        self.assertIn("immutable", hashed_css["body"])

        # The stand-in is answered by the stable-name location: never immutable.
        stable = nginx_conf.index(r"location ~* ^/subscription_webapp(_admin)?\.(css|js)$ {")
        stable_block = nginx_conf[stable : nginx_conf.index("}", stable)]
        self.assertIn('add_header Cache-Control "no-store, no-cache', stable_block)
        self.assertNotIn("immutable", stable_block)
        self.assertLess(hashed_css.start(), stable)

        # A missing hashed script still fails loudly; only styles fall back.
        hashed_js = re.search(
            r"location ~\* \^/subscription_webapp\(_admin\)\?\\\.\(min\\\.\)\?"
            r"(?:\[0-9a-f\]){8}\\\.js\$ \{(?P<body>[^}]*)\}",
            nginx_conf,
        )
        self.assertIsNotNone(hashed_js, "hashed script location is missing")
        assert hashed_js is not None
        self.assertIn("try_files $uri =404;", hashed_js["body"])

    def test_frontend_nginx_proxies_extensionless_information_pages_to_backend(self) -> None:
        nginx_conf = NGINX_CONF_PATH.read_text(encoding="utf-8")

        self.assertIn("Information pages are data-backed", nginx_conf)
        proxy_start = nginx_conf.index("Information pages are data-backed")
        proxy_block = nginx_conf[proxy_start : nginx_conf.index("\n\n", proxy_start)]
        self.assertIn("proxy_pass ${WEBAPP_BACKEND_UPSTREAM};", proxy_block)
        self.assertLess(proxy_start, nginx_conf.index("location / {"))

    def test_frontend_nginx_proxies_managed_documents_explicitly(self) -> None:
        nginx_conf = NGINX_CONF_PATH.read_text(encoding="utf-8")

        documents_start = nginx_conf.index('location ~ "^/docs/')
        documents_block = nginx_conf[documents_start : nginx_conf.index("\n\n", documents_start)]
        self.assertIn(
            r'location ~ "^/docs/[a-z0-9][a-z0-9-]{0,63}(?:/[a-z0-9][a-z0-9-]{0,63})*$"',
            documents_block,
        )
        self.assertIn("proxy_pass ${WEBAPP_BACKEND_UPSTREAM};", documents_block)
        self.assertLess(documents_start, nginx_conf.index("Information pages are data-backed"))

    def test_frontend_nginx_proxies_signed_plugin_assets(self) -> None:
        nginx_conf = NGINX_CONF_PATH.read_text(encoding="utf-8")
        self.assertIn("location ^~ /api/ {", nginx_conf)
        self.assertIn(r"location ~* \.(css|js|png|jpg|jpeg|gif|ico|svg|webp|mp4)$", nginx_conf)

    def test_plugin_upload_limit_fits_frontend_and_example_ingress(self) -> None:
        from bot.plugins.packages import MAX_ARCHIVE_BYTES

        deploy = NGINX_CONF_PATH.parents[2]
        for path in (
            NGINX_CONF_PATH,
            deploy / "docker/nginx/remnawave-minishop.conf",
            deploy / "examples/nginx/nginx.conf.template",
            deploy / "examples/angie/angie.conf.template",
        ):
            config = path.read_text(encoding="utf-8")
            upstream = (
                "${WEBAPP_BACKEND_UPSTREAM}"
                if path == NGINX_CONF_PATH
                else "http://remnawave_frontend"
            )
            for routes in ("(preview|stage)", "(install|repository/(preview|stage))"):
                with self.subTest(path=path, routes=routes):
                    location = f"location ~ ^/api/admin/plugins/{routes}$ {{"
                    self.assertIn(location, config)
                    block = re.split(r"\n\s*}", config.split(location, 1)[1], maxsplit=1)[0]
                    self.assertIn(f"proxy_pass {upstream};", block)
                    self.assertIn("proxy_read_timeout 360s;", block)
                    if routes == "(preview|stage)":
                        self.assertIn("proxy_request_buffering off;", block)
                        limit = re.search(r"client_max_body_size\s+(\d+)m;", block)
                        assert limit is not None
                        self.assertGreaterEqual(
                            int(limit[1]) * 1024 * 1024, MAX_ARCHIVE_BYTES + 65536
                        )

    def test_theme_upload_limit_fits_frontend_and_example_ingress(self) -> None:
        from config.theme_packages.models import MAX_ARCHIVE

        deploy = NGINX_CONF_PATH.parents[2]
        for path in (
            NGINX_CONF_PATH,
            deploy / "docker/nginx/remnawave-minishop.conf",
            deploy / "examples/nginx/nginx.conf.template",
            deploy / "examples/angie/angie.conf.template",
        ):
            config = path.read_text(encoding="utf-8").split("# SUBSCRIPTION_MINI_APP_URL")[-1]
            match = re.search(r"client_max_body_size\s+(\d+)m;", config)
            self.assertIsNotNone(match)
            assert match is not None
            self.assertGreaterEqual(int(match[1]) * 1024 * 1024, MAX_ARCHIVE + 65536)

    def test_worker_stage_does_not_copy_webapp_assets(self) -> None:
        # The worker runs background jobs and never serves the web shell, so it
        # should stay lean and not depend on the frontend build.
        worker_match = re.search(
            r"FROM\s+python-base\s+AS\s+worker(?P<body>.*?)(?:\nFROM\s|\Z)",
            self.dockerfile,
            flags=re.DOTALL,
        )
        self.assertIsNotNone(worker_match, "worker stage is missing")
        assert worker_match is not None
        self.assertNotIn("frontend-builder", worker_match.group("body"))


if __name__ == "__main__":
    unittest.main()
