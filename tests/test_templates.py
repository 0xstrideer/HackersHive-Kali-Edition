import copy
import json
import tarfile
import zipfile
from pathlib import Path

from core import paths
from core.app import App
from core.manifest import validate
from core.prompt_manager import PromptConfig, render_bash, render_zsh
from core.system import SystemInfo
from core.template_store import safe_extract
from core.theme_manager import TemplateError

from tests.fakes import EnvTestCase

XFCE = SystemInfo("kali", "Kali GNU/Linux", "2026.4", "Kali GNU/Linux Rolling", "XFCE", "x11", "4.20", "3.13", True)
BUILTIN_IDS = ("clean", "yellow", "hackershive")


class ManifestTests(EnvTestCase):
    def test_builtin_templates_are_valid(self):
        for template_id in BUILTIN_IDS:
            folder = paths.BUILTIN_TEMPLATES_DIR / template_id
            manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
            errors, warnings = validate(manifest, folder)
            self.assertEqual(errors, [], f"{template_id}: {errors}")
            self.assertEqual(warnings, [], f"{template_id}: {warnings}")

    def test_invalid_manifest_is_reported(self):
        base = json.loads((paths.BUILTIN_TEMPLATES_DIR / "yellow" / "manifest.json").read_text(encoding="utf-8"))
        cases = {
            ("settings", "panel", "background"): "amarelo",
            ("settings", "wallpaper", "image"): "../../../etc/passwd.png",
            ("settings", "prompt", "label"): "$(rm -rf ~)",
            ("settings", "terminal", "palette"): ["#000000"],
            ("version",): "1.0",
        }
        for keys, value in cases.items():
            manifest = copy.deepcopy(base)
            target = manifest
            for key in keys[:-1]:
                target = target[key]
            target[keys[-1]] = value
            errors, _ = validate(manifest, paths.BUILTIN_TEMPLATES_DIR / "yellow")
            self.assertTrue(errors, f"esperava erro para {keys}")

    def test_missing_file_is_error(self):
        manifest = json.loads((paths.BUILTIN_TEMPLATES_DIR / "clean" / "manifest.json").read_text(encoding="utf-8"))
        manifest["settings"]["wallpaper"]["image"] = "wallpaper/nao-existe.png"
        errors, _ = validate(manifest, paths.BUILTIN_TEMPLATES_DIR / "clean")
        self.assertTrue(any("não encontrado" in e for e in errors))

    def test_bad_setup_step(self):
        manifest = json.loads((paths.BUILTIN_TEMPLATES_DIR / "yellow" / "manifest.json").read_text(encoding="utf-8"))
        manifest["setup"][0]["repo"] = "http://example.com/x.git; rm -rf /"
        manifest["setup"][0]["run"] = ["../../bin/sh"]
        errors, _ = validate(manifest)
        self.assertGreaterEqual(len(errors), 2)


class PromptTests(EnvTestCase):
    def test_render(self):
        cfg = PromptConfig(label="hackers㉿hive", frame_color="#D7AF00", label_color="#FFD700")
        zsh = render_zsh(cfg)
        self.assertIn("%F{#D7AF00}", zsh)
        self.assertIn("hackers㉿hive", zsh)
        self.assertIn("38;2;215;175;0", render_bash(cfg))
        self.assertIn("%n@%m", render_zsh(PromptConfig(label="{user}@{host}", style="one_line")))

    def test_label_injection_rejected(self):
        for bad in ("$(id)", "a'b", "`x`", "a\\b", "%F{red}", "x" * 60):
            with self.assertRaises(ValueError):
                PromptConfig(label=bad)


class TemplateEngineTests(EnvTestCase):
    def setUp(self):
        super().setUp()
        self.app = App(env=self.env)
        themes = self.home / ".themes"
        for name in ("Kali-Dark",):
            (themes / name / "gtk-3.0").mkdir(parents=True)
            (themes / name / "xfwm4").mkdir(parents=True)
        icons = self.home / ".icons" / "Papirus-Dark"
        (icons / "48x48").mkdir(parents=True)
        (icons / "index.theme").write_text("[Icon Theme]\n", encoding="utf-8")

    def test_discovers_builtin(self):
        ids = {t.id for t in self.app.themes.templates()}
        self.assertTrue(set(BUILTIN_IDS) <= ids)

    def test_check_resolves_fallbacks_and_setup(self):
        report = self.app.themes.check(self.app.themes.get("hackershive"), XFCE)
        self.assertTrue(report.ok, report.errors)
        self.assertEqual(report.resolved["gtk_theme"], "Kali-Dark")  # Colloid ausente -> alternativa
        self.assertEqual(report.resolved["icon_theme"], "Papirus-Dark")
        self.assertTrue(report.needs_sudo)  # nome exibido "Hackers Hive"
        self.assertEqual(len(report.optional_setup), 1)

    def test_pending_setup_when_no_fallback(self):
        template = self.app.themes.get("yellow")
        template.manifest["settings"]["appearance"]["gtk_theme"] = ["Colloid-Yellow-Dark"]
        report = self.app.themes.check(template, XFCE)
        self.assertEqual([s["id"] for s in report.pending_setup], ["colloid-yellow"])

    def test_apply_and_restore_full_template(self):
        template = self.app.themes.get("hackershive")
        report = self.app.themes.check(template, XFCE)
        plan = self.app.themes.build_plan(template, report, allow_sudo=False)
        self.assertTrue(any("sudo" in w for w in plan.warnings))
        result = self.app.engine.apply(plan)
        self.assertTrue(result.ok, (result.error, [r.action.label for r in result.results if not r.ok]))
        self.assertEqual(self.xfconf.get("xsettings", "/Net/ThemeName"), ["Kali-Dark"])
        image = self.xfconf.get("xfce4-desktop", "/backdrop/screen0/monitorVirtual1/workspace0/last-image")[0]
        self.assertTrue(Path(image).is_file())
        self.assertTrue(image.startswith(str(self.env.data_dir)))
        self.assertIn("hackers㉿hive", (self.home / ".zshrc").read_text(encoding="utf-8"))
        scheme = self.home / ".local/share/qtermwidget5/color-schemes/HackersHive.colorscheme"
        self.assertIn("Color=255,193,7", scheme.read_text(encoding="utf-8"))
        self.assertTrue(self.xfconf.get("xfce4-panel", "/plugins/plugin-1/button-icon")[0].endswith(".jpg"))

        restored = self.app.restore.restore(self.app.restore.source("original"))
        self.assertTrue(restored.ok, [i.message for i in restored.items if not i.ok])
        self.assertEqual(self.xfconf.get("xfce4-desktop", "/backdrop/screen0/monitorVirtual1/workspace0/last-image"),
                         ["/usr/share/backgrounds/kali/kali.png"])
        self.assertFalse((self.home / ".zshrc").exists())
        self.assertFalse(scheme.exists())
        self.assertIsNone(self.xfconf.get("xfce4-panel", "/plugins/plugin-1/button-icon"))


class TemplateStoreTests(EnvTestCase):
    def setUp(self):
        super().setUp()
        self.app = App(env=self.env)

    def _make_template(self, version="1.0.0") -> Path:
        folder = self.home / "src" / "meu-tema"
        (folder / "wallpaper").mkdir(parents=True, exist_ok=True)
        (folder / "wallpaper" / "w.svg").write_text("<svg xmlns='http://www.w3.org/2000/svg'/>", encoding="utf-8")
        manifest = {"schema": 1, "id": "meu-tema", "name": "Meu Tema", "version": version, "description": "x",
                    "desktop": ["xfce"], "settings": {"wallpaper": {"image": "wallpaper/w.svg"}}}
        (folder / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
        return folder

    def test_import_update_remove(self):
        folder = self._make_template()
        template = self.app.store.import_from(folder)
        self.assertFalse(template.builtin)
        with self.assertRaises(FileExistsError):
            self.app.store.import_from(folder)
        _, updated = self.app.store.update("meu-tema")
        self.assertFalse(updated)
        self._make_template("1.1.0")
        template, updated = self.app.store.update("meu-tema")
        self.assertTrue(updated)
        self.assertEqual(template.version, "1.1.0")
        self.app.store.remove("meu-tema")
        with self.assertRaises(TemplateError):
            self.app.themes.get("meu-tema")
        with self.assertRaises(TemplateError):
            self.app.store.remove("clean")

    def test_zip_roundtrip_and_traversal(self):
        template = self.app.store.import_from(self._make_template())
        archive = self.app.store.export_archive(template, self.home / "out")
        self.app.store.remove(template.id)
        self.assertEqual(self.app.store.import_from(archive).id, "meu-tema")

        evil = self.home / "evil.zip"
        with zipfile.ZipFile(evil, "w") as zf:
            zf.writestr("../../evil.txt", "x")
        with self.assertRaises(TemplateError):
            safe_extract(evil, self.home / "x")

        evil_tar = self.home / "evil.tar"
        with tarfile.open(evil_tar, "w") as tf:
            info = tarfile.TarInfo("link")
            info.type = tarfile.SYMTYPE
            info.linkname = "/etc/passwd"
            tf.addfile(info)
        with self.assertRaises(TemplateError):
            safe_extract(evil_tar, self.home / "y")

    def test_export_current(self):
        template = self.app.themes.get("yellow")
        report = self.app.themes.check(template, XFCE)
        plan = self.app.themes.build_plan(template, report)
        self.app.engine.apply(plan)
        self.app.config.record_applied("yellow", plan.settings)
        exported, notes = self.app.store.export_current("Meu Export", "teste")
        errors, _ = validate(exported.manifest, exported.path)
        self.assertEqual(errors, [])
        self.assertEqual(exported.settings["terminal"]["scheme_name"], "KTC-Yellow")
        self.assertTrue((exported.path / exported.settings["wallpaper"]["image"]).is_file())
        self.assertTrue((exported.path / exported.settings["menu"]["icon"]).is_file())
